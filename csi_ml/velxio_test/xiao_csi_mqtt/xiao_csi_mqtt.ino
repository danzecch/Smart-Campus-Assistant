/*
  Smart Campus Room Assistant: CSI presence over MQTT (XIAO ESP32-S3 Sense, Velxio).

  No tunnel and no library needed: the board and the website both connect to a public MQTT broker,
  using the small MQTT client built into this sketch.
    website -> board   <TOPIC>/csi     every 2 s: 4-byte seq + 40 packets x 49 subcarrier groups (int16)
    board -> website   <TOPIC>/result  JSON with the on-device decision
  The presence model runs ON THE BOARD (same code as xiao_csi_presence.ino).
  TOPIC must match MQTT_TOPIC in campus_app/.env.
*/
#include <WiFi.h>
#include <math.h>
#include <string.h>

// ------------------------------- configuration ------------------------------------------------
const char* WIFI_SSID = "Velxio-GUEST";          // built-in open network
const char* MQTT_HOST = "broker.hivemq.com";     // public broker (alternative: test.mosquitto.org)
const int   MQTT_PORT = 1883;
const char* TOPIC     = "campus-CHANGE-ME";    // your own random topic, = MQTT_TOPIC in campus_app/.env (never commit the real one)
const char* ROOM      = "Z.1.09";                // informational; the website decides which room the board is in

// ==== MQTT_TYPES_BEGIN ====
// Types must come before the first function: the Arduino build inserts function prototypes there.
typedef struct mqtt_mini {
    int (*tx)(void* ctx, const uint8_t* b, int n);     /* write all bytes; returns n, or <0 on error      */
    int (*rx)(void* ctx, uint8_t* b, int n);           /* non-blocking read: bytes read, 0 none, <0 error */
    uint32_t (*now_ms)(void);
    void* ctx;
    void (*on_publish)(struct mqtt_mini* m, const char* topic, int tlen, const uint8_t* payload, int plen);
    uint8_t* buf; int bufsize;                         /* receive buffer (must fit the largest message)   */
    uint16_t keepalive_s, pid;
    uint32_t last_tx, last_rx;
    int st, mult, remlen, got, hdr, connack;           /* receive state machine                           */
} mqtt_mini_t;
// ==== MQTT_TYPES_END ====

// ==== CSI_FEATURE_BEGIN ====
// Plain C, no Arduino calls: test_feature_parity.py compiles this exact block on the laptop.
#define CSI_SUBC    980
#define CSI_GROUPS  49
#define CSI_PER_GRP 20
#define CSI_WIN     40          /* 2 s at 20 packets/s */
#define CSI_HORIZON 15          /* 15 windows = 30 s room decision */

static const float MODEL_COEF      = 3.5927522f;   /* from results/final_model.json */
static const float MODEL_INTERCEPT = -0.1936311f;

typedef struct {
    float g[CSI_WIN][CSI_GROUPS];   /* group-averaged magnitude per packet (7.8 kB) */
    int n;
} csi_window_t;

static float csi_cos[CSI_WIN], csi_sin[CSI_WIN];
static int csi_tables_ready = 0;

static void csi_window_reset(csi_window_t* w) { w->n = 0; }

/* pkt: 980 int16 values = round(magnitude * 10) */
static void csi_window_add(csi_window_t* w, const int16_t* pkt) {
    if (w->n >= CSI_WIN) return;
    for (int k = 0; k < CSI_GROUPS; k++) {
        int32_t s = 0;
        for (int j = 0; j < CSI_PER_GRP; j++) s += pkt[k * CSI_PER_GRP + j];
        w->g[w->n][k] = (float)s / (10.0f * CSI_PER_GRP);
    }
    w->n++;
}

/* pkt: 49 int16 values = round(group-mean magnitude * 10)  (compact "g49" format) */
static void csi_window_add_grouped(csi_window_t* w, const int16_t* pkt) {
    if (w->n >= CSI_WIN) return;
    for (int k = 0; k < CSI_GROUPS; k++) w->g[w->n][k] = (float)pkt[k] / 10.0f;
    w->n++;
}

/* log( median over groups of  energy(0.5-3 Hz) / energy(5-10 Hz) ).  ~ -0.6 for an empty room */
static float csi_feature(const csi_window_t* w) {
    if (!csi_tables_ready) {
        for (int t = 0; t < CSI_WIN; t++) {
            csi_cos[t] = cosf(2.0f * 3.14159265358979f * t / CSI_WIN);
            csi_sin[t] = sinf(2.0f * 3.14159265358979f * t / CSI_WIN);
        }
        csi_tables_ready = 1;
    }
    float ratio[CSI_GROUPS];
    float x[CSI_WIN];
    for (int k = 0; k < CSI_GROUPS; k++) {
        float mean = 0;
        for (int t = 0; t < CSI_WIN; t++) mean += w->g[t][k];
        mean /= CSI_WIN;
        for (int t = 0; t < CSI_WIN; t++) x[t] = w->g[t][k] - mean;
        float slow = 0, fast = 0;
        for (int b = 1; b <= CSI_WIN / 2; b++) {          /* DFT bin b = b * 0.5 Hz */
            if (b > 6 && b < 10) continue;                /* only bins 1-6 and 10-20 are used */
            float re = 0, im = 0;
            for (int t = 0; t < CSI_WIN; t++) {
                int i = (b * t) % CSI_WIN;
                re += x[t] * csi_cos[i];
                im -= x[t] * csi_sin[i];
            }
            float p = re * re + im * im;
            if (b <= 6) slow += p; else fast += p;
        }
        ratio[k] = slow / (fast + 1e-6f);
    }
    for (int i = 1; i < CSI_GROUPS; i++) {                 /* insertion sort for the median */
        float v = ratio[i]; int j = i - 1;
        while (j >= 0 && ratio[j] > v) { ratio[j + 1] = ratio[j]; j--; }
        ratio[j + 1] = v;
    }
    return logf(ratio[CSI_GROUPS / 2]);
}

static float csi_prob(float feature) {
    return 1.0f / (1.0f + expf(-(MODEL_COEF * feature + MODEL_INTERCEPT)));
}
// ==== CSI_FEATURE_END ====

// ==== MQTT_MINI_BEGIN ====
// Minimal MQTT 3.1.1 client (QoS 0): connect, subscribe, publish, keep-alive. Plain C, no library needed.
// The transport (read/write/millis) is plugged in, so test_mqtt_mini.py can test this exact code on a laptop.

static int mm_send(mqtt_mini_t* m, const uint8_t* b, int n) {
    int r = m->tx(m->ctx, b, n);
    if (r == n) m->last_tx = m->now_ms();
    return r == n ? 0 : -1;
}
static int mm_header(uint8_t* out, uint8_t type, int remlen) {        /* fixed header with varint length */
    int i = 0; out[i++] = type;
    do { uint8_t d = remlen % 128; remlen /= 128; if (remlen) d |= 0x80; out[i++] = d; } while (remlen);
    return i;
}
static int mm_str(uint8_t* out, const char* s, int len) { out[0] = len >> 8; out[1] = len & 255; memcpy(out + 2, s, len); return len + 2; }

/* handles one complete packet sitting in m->buf */
static void mm_packet(mqtt_mini_t* m) {
    int type = m->hdr >> 4;
    if (type == 2 && m->remlen >= 2) m->connack = m->buf[1];          /* CONNACK return code */
    else if (type == 3 && m->remlen >= 2) {                            /* PUBLISH */
        int tlen = (m->buf[0] << 8) | m->buf[1], off = 2 + tlen;
        if (((m->hdr >> 1) & 3) > 0) off += 2;                         /* packet id for QoS 1/2 */
        if (off <= m->remlen && m->on_publish)
            m->on_publish(m, (const char*)m->buf + 2, tlen, m->buf + off, m->remlen - off);
    }
}

/* call often: reads what has arrived, dispatches packets, sends keep-alive pings. <0 = connection lost */
static int mqtt_poll(mqtt_mini_t* m) {
    uint8_t c[256];
    for (;;) {
        int want = 1;
        if (m->st == 2) { want = m->remlen - m->got; if (want > (int)sizeof(c)) want = sizeof(c); }
        if (want <= 0) want = 1;
        int n = m->rx(m->ctx, c, want);
        if (n < 0) return -1;
        if (n == 0) break;
        m->last_rx = m->now_ms();
        for (int i = 0; i < n; i++) {
            uint8_t b = c[i];
            if (m->st == 0) { m->hdr = b; m->remlen = 0; m->mult = 1; m->got = 0; m->st = 1; }
            else if (m->st == 1) {
                m->remlen += (b & 127) * m->mult; m->mult *= 128;
                if (!(b & 128)) { if (m->remlen == 0) { mm_packet(m); m->st = 0; } else m->st = 2; }
            } else {
                if (m->got < m->bufsize) m->buf[m->got] = b;
                if (++m->got == m->remlen) { if (m->remlen <= m->bufsize) mm_packet(m); m->st = 0; }
            }
        }
    }
    uint32_t t = m->now_ms();
    if (m->keepalive_s && t - m->last_tx > (uint32_t)m->keepalive_s * 500u) {    /* ping at half keep-alive */
        uint8_t ping[2] = {0xC0, 0x00};
        if (mm_send(m, ping, 2) < 0) return -1;
    }
    if (m->keepalive_s && t - m->last_rx > (uint32_t)m->keepalive_s * 2000u) return -1;   /* broker silent */
    return 0;
}

/* sends CONNECT and waits for CONNACK. 0 = ok */
static int mqtt_connect(mqtt_mini_t* m, const char* client_id, uint16_t keepalive_s, uint32_t timeout_ms) {
    uint8_t p[128]; int idl = strlen(client_id), rl = 10 + 2 + idl, i;
    m->st = 0; m->connack = -1; m->keepalive_s = keepalive_s; m->last_rx = m->now_ms();
    i = mm_header(p, 0x10, rl);
    i += mm_str(p + i, "MQTT", 4);
    p[i++] = 4; p[i++] = 0x02; p[i++] = keepalive_s >> 8; p[i++] = keepalive_s & 255;   /* level 4, clean session */
    i += mm_str(p + i, client_id, idl);
    if (mm_send(m, p, i) < 0) return -1;
    uint32_t t0 = m->now_ms();
    while (m->connack < 0 && m->now_ms() - t0 < timeout_ms) if (mqtt_poll(m) < 0) return -1;
    return m->connack == 0 ? 0 : -1;
}

static int mqtt_subscribe(mqtt_mini_t* m, const char* topic) {
    uint8_t p[160]; int tl = strlen(topic), i = mm_header(p, 0x82, 2 + 2 + tl + 1);
    m->pid++; p[i++] = m->pid >> 8; p[i++] = m->pid & 255;
    i += mm_str(p + i, topic, tl); p[i++] = 0;                          /* QoS 0 */
    return mm_send(m, p, i);
}

static int mqtt_publish(mqtt_mini_t* m, const char* topic, const uint8_t* payload, int len) {
    uint8_t h[8 + 130]; int tl = strlen(topic);
    int i = mm_header(h, 0x30, 2 + tl + len);
    i += mm_str(h + i, topic, tl);
    if (mm_send(m, h, i) < 0) return -1;
    return len ? mm_send(m, payload, len) : 0;
}
// ==== MQTT_MINI_END ====


// ------------------------------- device state ------------------------------------------------
#define MSG_BYTES (4 + CSI_WIN * CSI_GROUPS * 2)  /* 3924 */
static WiFiClient net;
static mqtt_mini_t mq;
static uint8_t rxbuf[MSG_BYTES + 128];
static csi_window_t win;
static uint8_t inbuf[MSG_BYTES];
static bool have_msg = false;
static float hist[CSI_HORIZON];
static int hist_n = 0, hist_i = 0, occupied = -1;
static uint32_t received = 0, last_seq = 0, missed = 0;
static char t_csi[96], t_result[96], t_hello[96];

static int net_tx(void*, const uint8_t* b, int n) { return net.connected() ? (int)net.write(b, n) : -1; }
static int net_rx(void*, uint8_t* b, int n) {
    int a = net.available();
    if (a <= 0) return net.connected() ? 0 : -1;
    return net.read(b, a < n ? a : n);
}
static uint32_t net_ms(void) { return millis(); }

static void on_publish(mqtt_mini_t*, const char* topic, int tlen, const uint8_t* payload, int plen) {
    if (plen != MSG_BYTES) { Serial.printf("ignored message of %d bytes\n", plen); return; }
    memcpy(inbuf, payload, plen);
    have_msg = true;
}

static void connectWifi() {
    WiFi.mode(WIFI_STA);
    WiFi.begin(WIFI_SSID);
    Serial.print("WiFi: connecting");
    while (WiFi.status() != WL_CONNECTED) { delay(250); Serial.print("."); }
    Serial.printf(" ok, IP %s\n", WiFi.localIP().toString().c_str());
}

static void connectMqtt() {
    for (;;) {
        Serial.printf("MQTT: connecting to %s:%d ... ", MQTT_HOST, MQTT_PORT);
        net.stop();
        if (!net.connect(MQTT_HOST, MQTT_PORT)) { Serial.println("TCP failed, retry in 2 s"); delay(2000); continue; }
        net.setNoDelay(true);
        char id[32];
        snprintf(id, sizeof(id), "xiao-%08lx", (unsigned long)esp_random());
        if (mqtt_connect(&mq, id, 30, 8000) != 0) { Serial.println("no CONNACK, retry in 2 s"); delay(2000); continue; }
        mqtt_subscribe(&mq, t_csi);
        char hello[64];
        int hl = snprintf(hello, sizeof(hello), "board online (%s)", ROOM);
        mqtt_publish(&mq, t_hello, (const uint8_t*)hello, hl);
        Serial.println("ok, waiting for CSI windows");
        return;
    }
}

void setup() {
    Serial.begin(115200);
    delay(500);
    Serial.println("\n=== Smart Campus Room Assistant: CSI presence over MQTT ===");
    snprintf(t_csi, sizeof(t_csi), "%s/csi", TOPIC);
    snprintf(t_result, sizeof(t_result), "%s/result", TOPIC);
    snprintf(t_hello, sizeof(t_hello), "%s/hello", TOPIC);
    Serial.printf("Broker %s:%d, topic %s\n", MQTT_HOST, MQTT_PORT, TOPIC);
    mq.tx = net_tx; mq.rx = net_rx; mq.now_ms = net_ms; mq.ctx = NULL;
    mq.on_publish = on_publish; mq.buf = rxbuf; mq.bufsize = sizeof(rxbuf);
    connectWifi();
    connectMqtt();
}

void loop() {
    if (WiFi.status() != WL_CONNECTED) connectWifi();
    if (mqtt_poll(&mq) < 0) { Serial.println("MQTT: connection lost"); connectMqtt(); return; }
    if (!have_msg) { delay(5); return; }
    have_msg = false;

    // 1. unpack: 4-byte seq + 40 packets of 49 int16 values
    uint32_t seq; memcpy(&seq, inbuf, 4);
    if (last_seq && seq > last_seq + 1) missed += seq - last_seq - 1;
    last_seq = seq; received++;
    int16_t pkt[CSI_GROUPS];
    csi_window_reset(&win);
    for (int p = 0; p < CSI_WIN; p++) {
        memcpy(pkt, inbuf + 4 + p * CSI_GROUPS * 2, sizeof(pkt));
        csi_window_add_grouped(&win, pkt);
    }

    // 2. presence model on the device
    uint32_t t1 = micros();
    float feat = csi_feature(&win);
    float p = csi_prob(feat);
    uint32_t cpu_us = micros() - t1;

    // 3. 30-s rolling decision (15 windows)
    hist[hist_i] = p; hist_i = (hist_i + 1) % CSI_HORIZON; if (hist_n < CSI_HORIZON) hist_n++;
    float p30 = 0; for (int i = 0; i < hist_n; i++) p30 += hist[i]; p30 /= hist_n;
    if (hist_n >= 5) occupied = p30 > 0.5f ? 1 : 0;

    // 4. publish the result
    char body[256];
    int bl = snprintf(body, sizeof(body),
             "{\"room\":\"%s\",\"seq\":%lu,\"feature\":%.5f,\"p\":%.4f,\"p30\":%.4f,\"occupied\":%d,\"cpu_us\":%lu,\"heap\":%lu}",
             ROOM, (unsigned long)seq, feat, p, p30, occupied, (unsigned long)cpu_us, (unsigned long)ESP.getFreeHeap());
    bool ok = mqtt_publish(&mq, t_result, (const uint8_t*)body, bl) == 0;
    Serial.printf("seq=%lu feat=%+.3f p=%.2f p30=%.2f -> %s | model %lu us | %s | missed %lu\n",
                  (unsigned long)seq, feat, p, p30, occupied < 0 ? "deciding..." : (occupied ? "OCCUPIED" : "EMPTY"),
                  (unsigned long)cpu_us, ok ? "sent" : "SEND FAILED", (unsigned long)missed);
}

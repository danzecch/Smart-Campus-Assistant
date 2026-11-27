// Room node for XIAO ESP32-S3 Sense (Velxio simulator) or any ESP32-S3 with a camera.
// Same logic as board_logic.py (the tested reference). NOT yet run in Velxio: see VELXIO-STEPS.md.
// SIMULATED: sensor votes come from a script table below, person detector is a stub.
#include <WiFi.h>
#include <HTTPClient.h>
#include "esp_camera.h"
#include "mbedtls/base64.h"

const char* SSID = "Velxio-GUEST";
const char* PASS = "";
const char* SITE = "http://192.168.1.10:8080";   // laptop running kiosk_server.py (see VELXIO-STEPS.md)
const char* ROOM = "K1.07";

const int W = 160, H = 120, BLOCK = 4, THRESH = 28, MIN_BLOCKS = 3;
const unsigned long EMPTY_MS = 600000UL;          // 10 minutes. Use 20000 to test quickly in the simulator.
const float ROOM_W_M = 6.0, ROOM_D_M = 5.0;

uint8_t ref[W * H];
unsigned long emptySince = 0; bool isEmpty = false, scanned = false; int nObj = 0;

// SIMULATED sensor votes: 0 = empty, 1 = occupied. Replace by real Wi-Fi / radar reads.
bool wifiOccupied() { return millis() < 5000; }
bool radarOccupied() { return millis() < 5000; }
bool personInFrame(const uint8_t*) { return false; }   // stub for the NPU person detector

bool grabGray(uint8_t* out) {
  camera_fb_t* fb = esp_camera_fb_get();
  if (!fb || fb->len < W * H) { if (fb) esp_camera_fb_return(fb); return false; }
  memcpy(out, fb->buf, W * H);
  esp_camera_fb_return(fb);
  return true;
}

void blockMeans(const uint8_t* f, int* o) {
  int bw = W / BLOCK, bh = H / BLOCK;
  for (int by = 0; by < bh; by++) for (int bx = 0; bx < bw; bx++) {
    int s = 0;
    for (int j = 0; j < BLOCK; j++) for (int i = 0; i < BLOCK; i++) s += f[(by * BLOCK + j) * W + bx * BLOCK + i];
    o[by * bw + bx] = s / (BLOCK * BLOCK);
  }
}

// largest connected group of changed blocks -> box in pixels; false if nothing new
bool changedBox(const uint8_t* cur, int* bx0, int* by0, int* bw_, int* bh_) {
  const int bw = W / BLOCK, bh = H / BLOCK, n = bw * bh;
  static int a[(W / BLOCK) * (H / BLOCK)], b[(W / BLOCK) * (H / BLOCK)], d[(W / BLOCK) * (H / BLOCK)];
  static uint8_t hit[(W / BLOCK) * (H / BLOCK)], seen[(W / BLOCK) * (H / BLOCK)];
  static int stack[(W / BLOCK) * (H / BLOCK)], best[(W / BLOCK) * (H / BLOCK)], grp[(W / BLOCK) * (H / BLOCK)];
  blockMeans(ref, a); blockMeans(cur, b);
  for (int i = 0; i < n; i++) d[i] = b[i] - a[i];
  int srt[(W / BLOCK) * (H / BLOCK)]; memcpy(srt, d, sizeof(int) * n);
  for (int i = 1; i < n; i++) { int v = srt[i], j = i - 1; while (j >= 0 && srt[j] > v) { srt[j + 1] = srt[j]; j--; } srt[j + 1] = v; }
  int shift = srt[n / 2];                       // global light change = median difference
  for (int i = 0; i < n; i++) { hit[i] = abs(d[i] - shift) > THRESH; seen[i] = 0; }
  int bestN = 0;
  for (int s = 0; s < n; s++) {
    if (!hit[s] || seen[s]) continue;
    int sp = 0, g = 0; stack[sp++] = s; seen[s] = 1;
    while (sp) {
      int c = stack[--sp]; grp[g++] = c; int x = c % bw, y = c / bw;
      int nb[4] = {x + 1 < bw ? c + 1 : -1, x > 0 ? c - 1 : -1, y + 1 < bh ? c + bw : -1, y > 0 ? c - bw : -1};
      for (int k = 0; k < 4; k++) if (nb[k] >= 0 && hit[nb[k]] && !seen[nb[k]]) { seen[nb[k]] = 1; stack[sp++] = nb[k]; }
    }
    if (g > bestN) { bestN = g; memcpy(best, grp, sizeof(int) * g); }
  }
  if (bestN < MIN_BLOCKS) return false;
  int x0 = bw, x1 = 0, y0 = bh, y1 = 0;
  for (int i = 0; i < bestN; i++) { int x = best[i] % bw, y = best[i] / bw; x0 = min(x0, x); x1 = max(x1, x + 1); y0 = min(y0, y); y1 = max(y1, y + 1); }
  *bx0 = x0 * BLOCK; *by0 = y0 * BLOCK; *bw_ = (x1 - x0) * BLOCK; *bh_ = (y1 - y0) * BLOCK;
  return true;
}

void post(const String& path, const String& body) {
  HTTPClient http; http.begin(String(SITE) + path); http.addHeader("Content-Type", "application/json");
  int code = http.POST(body); Serial.printf("POST %s -> %d\n", path.c_str(), code); http.end();
}

void sendFlag(const uint8_t* cur, int x, int y, int w, int h) {
  uint8_t* crop = (uint8_t*)malloc(w * h);                       // only the item leaves the board
  for (int j = 0; j < h; j++) memcpy(crop + j * w, cur + (y + j) * W + x, w);
  uint8_t* jpg = nullptr; size_t jlen = 0;
  if (!fmt2jpg(crop, w * h, w, h, PIXFORMAT_GRAYSCALE, 80, &jpg, &jlen)) { free(crop); return; }
  size_t blen = 0; mbedtls_base64_encode(nullptr, 0, &blen, jpg, jlen);
  char* b64 = (char*)malloc(blen + 1); mbedtls_base64_encode((unsigned char*)b64, blen, &blen, jpg, jlen); b64[blen] = 0;
  nObj++;
  String body = String("{\"flag\":{\"object_id\":\"brd-") + nObj + "\",\"room_id\":\"" + ROOM + "\",\"label\":\"unknown\",\"x_m\":" +
                String((x + w / 2.0) / W * ROOM_W_M, 2) + ",\"y_m\":" + String((y + h / 2.0) / H * ROOM_D_M, 2) +
                ",\"first_seen\":\"2026-11-28T09:20:00Z\",\"photo_deleted\":true,\"source\":\"sim\"},\"crop\":\"data:image/jpeg;base64," + b64 + "\"}";
  post("/api/flag", body);
  free(b64); free(jpg); free(crop);
}

void setup() {
  Serial.begin(115200);
  camera_config_t c = {};  // pin map for XIAO ESP32-S3 Sense: take it from the Velxio example, same board
  c.pixel_format = PIXFORMAT_GRAYSCALE; c.frame_size = FRAMESIZE_QQVGA; c.fb_count = 1;
  esp_camera_init(&c);
  WiFi.begin(SSID, PASS); while (WiFi.status() != WL_CONNECTED) delay(200);
  delay(500); grabGray(ref);                                      // "morning photo" of the empty room
}

void loop() {
  bool occ = wifiOccupied() || radarOccupied();
  if (occ) { emptySince = 0; isEmpty = false; scanned = false; }
  else if (!isEmpty) { isEmpty = true; emptySince = millis(); }
  bool open = isEmpty && millis() - emptySince >= EMPTY_MS;
  post("/api/room_state", String("{\"room_id\":\"") + ROOM + "\",\"state\":\"" + (occ ? "occupied" : "empty") +
       "\",\"wifi_vote\":\"" + (wifiOccupied() ? "occupied" : "empty") + "\",\"radar_vote\":\"" + (radarOccupied() ? "occupied" : "empty") +
       "\",\"confidence\":0.95,\"empty_minutes\":" + (isEmpty ? (millis() - emptySince) / 60000 : 0) +
       ",\"camera\":\"" + (open ? "open" : "locked") + "\",\"source\":\"sim\"}");
  if (open && !scanned) {
    scanned = true;
    static uint8_t cur[W * H];
    if (grabGray(cur) && !personInFrame(cur)) {                  // a photo with a person is dropped here
      int x, y, w, h; if (changedBox(cur, &x, &y, &w, &h)) sendFlag(cur, x, y, w, h);
    }                                                            // `cur` is overwritten next time: no photo kept
  }
  delay(10000);
}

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

// ---- CORE BEGIN (identical to board_logic.py: block means, light removal, up to MAX_ITEMS new items; tested by tests/test_board_cpp.py)
const int MAX_ITEMS = 4;
const int BWN = W / BLOCK, BHN = H / BLOCK, NB = BWN * BHN;

void blockMeans(const uint8_t* f, int* o) {
  for (int by = 0; by < BHN; by++) for (int bx = 0; bx < BWN; bx++) {
    int s = 0;
    for (int j = 0; j < BLOCK; j++) for (int i = 0; i < BLOCK; i++) s += f[(by * BLOCK + j) * W + bx * BLOCK + i];
    o[by * BWN + bx] = s / (BLOCK * BLOCK);
  }
}

int medianOf(int* v, int n) {                   // sorted(v)[n // 2]
  for (int i = 1; i < n; i++) { int x = v[i], j = i - 1; while (j >= 0 && v[j] > x) { v[j + 1] = v[j]; j--; } v[j + 1] = x; }
  return v[n / 2];
}

// lights on/off, sun, a lamp on one side: take away the median of every column, then of every row
void removeLight(int* d) {
  int t[(W / BLOCK) > (H / BLOCK) ? (W / BLOCK) : (H / BLOCK)];
  for (int x = 0; x < BWN; x++) {
    for (int y = 0; y < BHN; y++) t[y] = d[y * BWN + x];
    int m = medianOf(t, BHN);
    for (int y = 0; y < BHN; y++) d[y * BWN + x] -= m;
  }
  for (int y = 0; y < BHN; y++) {
    for (int x = 0; x < BWN; x++) t[x] = d[y * BWN + x];
    int m = medianOf(t, BWN);
    for (int x = 0; x < BWN; x++) d[y * BWN + x] -= m;
  }
}

// up to MAX_ITEMS groups of changed blocks, largest first -> boxes in pixels out[k] = {x, y, w, h}; returns how many
int changedBoxes(const uint8_t* refF, const uint8_t* cur, int out[][4]) {
  static int a[NB], b[NB], d[NB], stack[NB], grp[NB];
  static uint8_t hit[NB], seen[NB];
  static int gx0[NB], gy0[NB], gx1[NB], gy1[NB], gn[NB];
  blockMeans(refF, a); blockMeans(cur, b);
  for (int i = 0; i < NB; i++) d[i] = b[i] - a[i];
  removeLight(d);
  for (int i = 0; i < NB; i++) { hit[i] = abs(d[i]) > THRESH; seen[i] = 0; }
  int ng = 0;
  for (int s = 0; s < NB; s++) {                // row by row, like board_logic.py
    if (!hit[s] || seen[s]) continue;
    int sp = 0, g = 0; stack[sp++] = s; seen[s] = 1;
    while (sp) {
      int c = stack[--sp]; grp[g++] = c; int x = c % BWN, y = c / BWN;
      int nb[4] = {x + 1 < BWN ? c + 1 : -1, x > 0 ? c - 1 : -1, y + 1 < BHN ? c + BWN : -1, y > 0 ? c - BWN : -1};
      for (int k = 0; k < 4; k++) if (nb[k] >= 0 && hit[nb[k]] && !seen[nb[k]]) { seen[nb[k]] = 1; stack[sp++] = nb[k]; }
    }
    if (g < MIN_BLOCKS) continue;
    int x0 = BWN, x1 = 0, y0 = BHN, y1 = 0;
    for (int i = 0; i < g; i++) { int x = grp[i] % BWN, y = grp[i] / BWN; if (x < x0) x0 = x; if (x + 1 > x1) x1 = x + 1; if (y < y0) y0 = y; if (y + 1 > y1) y1 = y + 1; }
    int at = ng;                                // stable insertion, largest first
    while (at > 0 && gn[at - 1] < g) { gx0[at] = gx0[at - 1]; gy0[at] = gy0[at - 1]; gx1[at] = gx1[at - 1]; gy1[at] = gy1[at - 1]; gn[at] = gn[at - 1]; at--; }
    gx0[at] = x0; gy0[at] = y0; gx1[at] = x1; gy1[at] = y1; gn[at] = g; ng++;
  }
  if (ng > MAX_ITEMS) ng = MAX_ITEMS;
  for (int k = 0; k < ng; k++) { out[k][0] = gx0[k] * BLOCK; out[k][1] = gy0[k] * BLOCK; out[k][2] = (gx1[k] - gx0[k]) * BLOCK; out[k][3] = (gy1[k] - gy0[k]) * BLOCK; }
  return ng;
}
// ---- CORE END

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
      int boxes[MAX_ITEMS][4]; int n = changedBoxes(ref, cur, boxes);
      for (int k = 0; k < n; k++) sendFlag(cur, boxes[k][0], boxes[k][1], boxes[k][2], boxes[k][3]);   // one flag per item
    }                                                            // `cur` is overwritten next time: no photo kept
  }
  delay(10000);
}

// Paste AFTER lines 1-69 of Velxio's example "seeed-round-display-clock" (up to `static RoundDisplay tft;`)
// and add `#include "esp_camera.h"` after `#include <SD.h>`. Tested: compiles and runs in Velxio (2026-11-28).
// ===== Room node: Wi-Fi + radar vote (SIMULATED), 10 min gate, person drop (stub), new-object box =====
#define TFT_BL PIN_BL
const int W = 160, H = 120, BLOCK = 4, THRESH = 28, MIN_BLOCKS = 3, NB = (160 / 4) * (120 / 4);
const unsigned long EMPTY_MS = 20000UL;  // real: 600000 (10 min). Short for the simulator.
const float ROOM_W_M = 6.0, ROOM_D_M = 5.0;

static uint8_t refImg[W * H];
static uint8_t cur[W * H];
unsigned long emptySince = 0;
bool isEmpty = false, scanned = false;
int nObj = 0;
int lastShown = -1;

bool wifiOccupied() { return millis() < 5000; }   // SIMULATED sensor vote
bool radarOccupied() { return millis() < 5000; }  // SIMULATED sensor vote
bool personInFrame(const uint8_t*) { return false; }  // stub for the NPU person detector

void show(const char* l1, const char* l2, uint16_t col) {
  tft.fillScreen(TFT_BLACK);
  tft.setTextColor(col, TFT_BLACK);
  tft.setTextSize(2);
  tft.setCursor(40, 80);
  tft.print(l1);
  tft.setCursor(40, 115);
  tft.setTextSize(3);
  tft.print(l2);
  tft.setTextSize(2);
  tft.setCursor(60, 170);
  tft.print("K1.07");
}

bool grabGray(uint8_t* out) {
  camera_fb_t* fb = esp_camera_fb_get();
  if (!fb) return false;
  if (fb->len < (size_t)(W * H)) { esp_camera_fb_return(fb); return false; }
  memcpy(out, fb->buf, W * H);
  esp_camera_fb_return(fb);
  return true;
}

void blockMeans(const uint8_t* f, int* o) {
  int bw = W / BLOCK, bh = H / BLOCK;
  for (int by = 0; by < bh; by++)
    for (int bx = 0; bx < bw; bx++) {
      int s = 0;
      for (int j = 0; j < BLOCK; j++)
        for (int i = 0; i < BLOCK; i++) s += f[(by * BLOCK + j) * W + bx * BLOCK + i];
      o[by * bw + bx] = s / (BLOCK * BLOCK);
    }
}

bool changedBox(const uint8_t* img, int* ox, int* oy, int* ow, int* oh) {
  const int bw = W / BLOCK, bh = H / BLOCK, n = NB;
  static int a[NB], b[NB], d[NB], srt[NB], stack[NB], best[NB], grp[NB];
  static uint8_t hit[NB], seen[NB];
  blockMeans(refImg, a);
  blockMeans(img, b);
  for (int i = 0; i < n; i++) { d[i] = b[i] - a[i]; srt[i] = d[i]; }
  for (int i = 1; i < n; i++) { int v = srt[i], j = i - 1; while (j >= 0 && srt[j] > v) { srt[j + 1] = srt[j]; j--; } srt[j + 1] = v; }
  int shift = srt[n / 2];
  for (int i = 0; i < n; i++) { hit[i] = abs(d[i] - shift) > THRESH; seen[i] = 0; }
  int bestN = 0;
  for (int s = 0; s < n; s++) {
    if (!hit[s] || seen[s]) continue;
    int sp = 0, g = 0;
    stack[sp++] = s; seen[s] = 1;
    while (sp) {
      int c = stack[--sp]; grp[g++] = c;
      int x = c % bw, y = c / bw;
      int nbr[4] = {x + 1 < bw ? c + 1 : -1, x > 0 ? c - 1 : -1, y + 1 < bh ? c + bw : -1, y > 0 ? c - bw : -1};
      for (int k = 0; k < 4; k++) if (nbr[k] >= 0 && hit[nbr[k]] && !seen[nbr[k]]) { seen[nbr[k]] = 1; stack[sp++] = nbr[k]; }
    }
    if (g > bestN) { bestN = g; memcpy(best, grp, sizeof(int) * g); }
  }
  if (bestN < MIN_BLOCKS) return false;
  int x0 = bw, x1 = 0, y0 = bh, y1 = 0;
  for (int i = 0; i < bestN; i++) { int x = best[i] % bw, y = best[i] / bw; x0 = min(x0, x); x1 = max(x1, x + 1); y0 = min(y0, y); y1 = max(y1, y + 1); }
  *ox = x0 * BLOCK; *oy = y0 * BLOCK; *ow = (x1 - x0) * BLOCK; *oh = (y1 - y0) * BLOCK;
  return true;
}

void setup() {
  pinMode(44, INPUT_PULLUP);
  Serial.begin(115200);
  pinMode(TFT_BL, OUTPUT);
  digitalWrite(TFT_BL, HIGH);
  tft.init();
  tft.setRotation(0);
  show("starting", "...", TFT_WHITE);

  camera_config_t c = {};
  c.ledc_channel = LEDC_CHANNEL_0; c.ledc_timer = LEDC_TIMER_0;
  c.pin_d0 = 15; c.pin_d1 = 17; c.pin_d2 = 18; c.pin_d3 = 16; c.pin_d4 = 14; c.pin_d5 = 12; c.pin_d6 = 11; c.pin_d7 = 48;
  c.pin_xclk = 10; c.pin_pclk = 13; c.pin_vsync = 38; c.pin_href = 47;
  c.pin_sccb_sda = 40; c.pin_sccb_scl = 39; c.pin_pwdn = -1; c.pin_reset = -1;
  c.xclk_freq_hz = 20000000; c.pixel_format = PIXFORMAT_GRAYSCALE; c.frame_size = FRAMESIZE_QQVGA;
  c.fb_count = 1; c.grab_mode = CAMERA_GRAB_LATEST; c.fb_location = CAMERA_FB_IN_PSRAM;
  esp_err_t err = esp_camera_init(&c);
  Serial.print("camera init: "); Serial.println((int)err);
  delay(500);
  Serial.println(grabGray(refImg) ? "morning photo taken" : "morning photo FAILED");
}

void loop() {
  bool occ = wifiOccupied() || radarOccupied();
  if (occ) { emptySince = 0; isEmpty = false; scanned = false; }
  else if (!isEmpty) { isEmpty = true; emptySince = millis(); }
  bool open = isEmpty && millis() - emptySince >= EMPTY_MS;
  int st = occ ? 0 : (open ? 2 : 1);
  if (st != lastShown) {
    lastShown = st;
    if (st == 0) { show("room", "OCCUPIED", TFT_RED); Serial.println("state occupied, camera locked"); }
    if (st == 1) { show("empty, camera", "LOCKED", TFT_ORANGE); Serial.println("state empty, camera locked"); }
    if (st == 2) { show("camera", "OPEN", TFT_GREEN); Serial.println("state empty long enough, camera open"); }
  }
  if (open && !scanned) {
    scanned = true;
    if (!grabGray(cur)) { Serial.println("grab failed"); }
    else if (personInFrame(cur)) { Serial.println("person: photo dropped"); show("person seen", "DROPPED", TFT_RED); }
    else {
      int x, y, w, h;
      if (changedBox(cur, &x, &y, &w, &h)) {
        nObj++;
        Serial.print("object_flag x_m="); Serial.print((x + w / 2.0) / W * ROOM_W_M);
        Serial.print(" y_m="); Serial.print((y + h / 2.0) / H * ROOM_D_M);
        Serial.print(" box="); Serial.print(x); Serial.print(","); Serial.print(y); Serial.print(","); Serial.print(w); Serial.print(","); Serial.println(h);
        show("NEW ITEM", "FOUND", TFT_GREEN);
      } else { Serial.println("nothing new"); show("nothing", "NEW", TFT_WHITE); }
    }
  }
  delay(500);
}

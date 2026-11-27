// Paste AFTER lines 1-69 of Velxio's example "seeed-round-display-clock" (up to `static RoundDisplay tft;`)
// and add `#include "esp_camera.h"` after `#include <SD.h>`. Door camera version. Tested in Velxio 2026-11-28: gate, refusal, photo taken. Sending to the site is NOT in this version.
// ===== Door camera: unlocks only when Wi-Fi + radar say the room is empty (SIMULATED votes) =====
#define TFT_BL PIN_BL
const int W = 160, H = 120;
const unsigned long EMPTY_MS = 20000UL;  // real: 600000 (10 min). Short for the simulator.
static uint8_t cur[W * H];
unsigned long emptySince = 0;
bool isEmpty = false;
int lastShown = -1;

bool wifiOccupied() { return millis() < 5000; }   // SIMULATED sensor vote
bool radarOccupied() { return millis() < 5000; }  // SIMULATED sensor vote
bool faceInFrame(const uint8_t*) { return false; }  // stub for the NPU face/person detector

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
  Serial.println("type s in the serial box = the button next to the camera");
}

void loop() {
  bool occ = wifiOccupied() || radarOccupied();
  if (occ) { emptySince = 0; isEmpty = false; }
  else if (!isEmpty) { isEmpty = true; emptySince = millis(); }
  bool open = isEmpty && millis() - emptySince >= EMPTY_MS;
  int st = occ ? 0 : (open ? 2 : 1);
  if (st != lastShown) {
    lastShown = st;
    if (st == 0) { show("room", "OCCUPIED", TFT_RED); Serial.println("room occupied, camera locked"); }
    if (st == 1) { show("empty, camera", "LOCKED", TFT_ORANGE); Serial.println("room empty, camera locked"); }
    if (st == 2) { show("show the item", "READY", TFT_GREEN); Serial.println("room empty long enough, camera ready"); }
  }
  while (Serial.available()) {
    char ch = Serial.read();
    if (ch != 's') continue;
    if (!open) { Serial.println("photo refused: room not empty long enough"); show("REFUSED", "room busy", TFT_RED); delay(1500); lastShown = -1; continue; }
    if (!grabGray(cur)) { Serial.println("grab failed"); continue; }
    if (faceInFrame(cur)) { Serial.println("face seen: photo dropped"); show("face seen", "DROPPED", TFT_RED); delay(1500); lastShown = -1; continue; }
    long sum = 0;
    for (int i = 0; i < W * H; i++) sum += cur[i];
    Serial.print("photo taken, bytes="); Serial.print(W * H); Serial.print(" avg_brightness="); Serial.println(sum / (W * H));
    Serial.println("-> would send the photo to the kiosk (POST /api/found), then drop it");
    memset(cur, 0, sizeof(cur));
    show("PHOTO SENT", "thanks", TFT_GREEN);
    delay(2000); lastShown = -1;
  }
  delay(200);
}

// Paste AFTER lines 1-69 of Velxio's example "seeed-round-display-clock" (up to `static RoundDisplay tft;`)
// and add `#include "esp_camera.h"` and `#include "mbedtls/base64.h"` after `#include <SD.h>`.
// ===== Room camera (ceiling, 0.3 MP). The board does NOT decide "empty": the server does (Wi-Fi CSI on the campus site). =====
// ONE photo only: the board takes it when the server confirms the room is empty. The server detects the objects in it.
// In the real device the confirmation arrives over Wi-Fi/MQTT. In Velxio the bridge (velxio_bridge.js) types `c` into the serial box.
// Serial commands: c = server confirmed "room empty, camera open"  -> take the AFTER photo and send it
//                  b = take the BEFORE (empty room) photo           o = room occupied again (locks the camera)
// Photos leave as short base64 lines: @@AFTER <seq> <i>/<total> <chunk> (the bridge puts them together)  (the server finds the left items; nothing is kept on the board)
#define TFT_BL PIN_BL
bool confirmed = false;
int seq = 0, lastShown = -1;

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

// returns 1 sent, 0 grab failed, -1 face seen. The photo is printed as base64, then dropped.
bool faceInFrame(const uint8_t*, size_t) { return false; }  // stub for the NPU face detector (person gate)
int takeAndSend(const char* kind) {
  camera_fb_t* fb = esp_camera_fb_get();
  if (!fb) return 0;
  if (faceInFrame(fb->buf, fb->len)) { esp_camera_fb_return(fb); return -1; }
  size_t need = 0;
  mbedtls_base64_encode(nullptr, 0, &need, fb->buf, fb->len);
  char* out = (char*)malloc(need + 1);
  mbedtls_base64_encode((unsigned char*)out, need, &need, fb->buf, fb->len);
  out[need] = 0;
  // short lines (300 chars each): "@@AFTER <seq> <i>/<total> <chunk>" - long serial lines get cut off in Velxio's monitor
  const int CH = 300; int total = (need + CH - 1) / CH; ++seq;
  for (int i = 0; i < total; i++) {
    Serial.print("@@"); Serial.print(kind); Serial.print(" "); Serial.print(seq); Serial.print(" "); Serial.print(i + 1); Serial.print("/"); Serial.print(total); Serial.print(" ");
    for (int k = i * CH; k < (i + 1) * CH && k < (int)need; k++) Serial.write(out[k]);
    Serial.println();
  }
  Serial.print(kind); Serial.print(" photo taken, jpeg bytes="); Serial.println((int)fb->len);
  free(out);
  esp_camera_fb_return(fb);  // nothing is kept on the board
  return 1;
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
  c.xclk_freq_hz = 20000000; c.pixel_format = PIXFORMAT_JPEG; c.frame_size = FRAMESIZE_QVGA; c.jpeg_quality = 12;
  c.fb_count = 1; c.grab_mode = CAMERA_GRAB_LATEST; c.fb_location = CAMERA_FB_IN_PSRAM;
  esp_err_t err = esp_camera_init(&c);
  Serial.print("camera init: "); Serial.println((int)err);
  Serial.println("serial: c = server confirmed empty (take AFTER photo), b = BEFORE photo, o = occupied");
  delay(1500);
}

void loop() {
  int st = confirmed ? 1 : 0;
  if (st != lastShown) {
    lastShown = st;
    if (st == 0) { show("waiting for", "SERVER", TFT_ORANGE); Serial.println("waiting for the server to confirm the room is empty"); }
  }
  while (Serial.available()) {
    char ch = Serial.read();
    if (ch == 'o') { confirmed = false; lastShown = -1; Serial.println("room occupied, camera locked"); continue; }
    if (ch == 'b') { if (takeAndSend("BEFORE") == 1) { show("empty room", "SAVED", TFT_BLUE); delay(1500); lastShown = -1; } continue; }
    if (ch != 'c') continue;
    confirmed = true;
    Serial.println("server says: room empty, camera open");
    show("room empty", "TAKING", TFT_GREEN);
    int r = takeAndSend("AFTER");
    if (r == 0) { Serial.println("grab failed"); continue; }
    if (r < 0) { Serial.println("face seen: photo dropped"); show("face seen", "DROPPED", TFT_RED); delay(1500); lastShown = -1; continue; }
    show("PHOTO SENT", "to server", TFT_GREEN);
    delay(2000); lastShown = -1;
  }
  delay(200);
}

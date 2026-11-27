// Paste AFTER lines 1-69 of Velxio's example "seeed-round-display-clock" (up to `static RoundDisplay tft;`)
// and add `#include "esp_camera.h"` and `#include "mbedtls/base64.h"` after `#include <SD.h>`. Door camera + site bridge version (serial lines @@ROOM / @@PHOTO, read by velxio_bridge.js).
// ===== Door camera: unlocks only when Wi-Fi + radar say the room is empty (SIMULATED votes) =====
// Serial commands (type in the Velxio serial box): s = button next to the camera, o = someone enters, e = room empties.
#define TFT_BL PIN_BL
const unsigned long EMPTY_MS = 20000UL;  // real: 600000 (10 min). Short for the simulator.
bool simOcc = true, manual = false;
unsigned long emptySince = 0, lastRoom = 0;
bool isEmpty = false;
int lastShown = -1, roomSeq = 0, photoSeq = 0;

bool wifiOccupied() { if (!manual && millis() > 5000) simOcc = false; return simOcc; }  // SIMULATED sensor vote
bool radarOccupied() { return simOcc; }                                                 // SIMULATED sensor vote
bool faceInFrame(const uint8_t*, size_t) { return false; }                              // stub for the NPU face detector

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

void emitRoom(bool occ, bool open) {
  Serial.print("@@ROOM "); Serial.print(++roomSeq);
  Serial.print(" {\"room_id\":\"K1.07\",\"state\":\""); Serial.print(occ ? "occupied" : "empty");
  Serial.print("\",\"wifi_vote\":\""); Serial.print(wifiOccupied() ? "occupied" : "empty");
  Serial.print("\",\"radar_vote\":\""); Serial.print(radarOccupied() ? "occupied" : "empty");
  Serial.print("\",\"confidence\":0.95,\"empty_minutes\":"); Serial.print(isEmpty ? (millis() - emptySince) / 60000 : 0);
  Serial.print(",\"camera\":\""); Serial.print(open ? "open" : "locked"); Serial.println("\",\"source\":\"sim\"}");
}

// returns 1 sent, 0 grab failed, -1 face seen. The photo is printed as base64, then dropped.
int takeAndSend() {
  camera_fb_t* fb = esp_camera_fb_get();
  if (!fb) return 0;
  if (faceInFrame(fb->buf, fb->len)) { esp_camera_fb_return(fb); return -1; }
  size_t need = 0;
  mbedtls_base64_encode(nullptr, 0, &need, fb->buf, fb->len);
  char* out = (char*)malloc(need + 1);
  mbedtls_base64_encode((unsigned char*)out, need, &need, fb->buf, fb->len);
  out[need] = 0;
  Serial.print("@@PHOTO "); Serial.print(++photoSeq); Serial.print(" "); Serial.println(out);
  Serial.print("photo taken, jpeg bytes="); Serial.println((int)fb->len);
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
  Serial.println("serial: s = button, o = someone enters, e = room empties");
}

void loop() {
  bool occ = wifiOccupied() || radarOccupied();
  if (occ) { emptySince = 0; isEmpty = false; }
  else if (!isEmpty) { isEmpty = true; emptySince = millis(); }
  bool open = isEmpty && millis() - emptySince >= EMPTY_MS;
  int st = occ ? 0 : (open ? 2 : 1);
  if (st != lastShown) {
    lastShown = st; lastRoom = 0;
    if (st == 0) { show("room", "OCCUPIED", TFT_RED); Serial.println("room occupied, camera locked"); }
    if (st == 1) { show("empty, camera", "LOCKED", TFT_ORANGE); Serial.println("room empty, camera locked"); }
    if (st == 2) { show("show the item", "READY", TFT_GREEN); Serial.println("room empty long enough, camera ready"); }
  }
  if (millis() - lastRoom > 5000) { lastRoom = millis(); emitRoom(occ, open); }
  while (Serial.available()) {
    char ch = Serial.read();
    if (ch == 'o') { simOcc = true; manual = true; continue; }
    if (ch == 'e') { simOcc = false; manual = true; continue; }
    if (ch != 's') continue;
    if (!open) { Serial.println("photo refused: room not empty long enough"); show("REFUSED", "room busy", TFT_RED); delay(1500); lastShown = -1; continue; }
    int r = takeAndSend();
    if (r == 0) { Serial.println("grab failed"); continue; }
    if (r < 0) { Serial.println("face seen: photo dropped"); show("face seen", "DROPPED", TFT_RED); delay(1500); lastShown = -1; continue; }
    show("PHOTO SENT", "thanks", TFT_GREEN);
    delay(2000); lastShown = -1;
  }
  delay(200);
}

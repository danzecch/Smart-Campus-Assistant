"""
Rough Arduino-style compile check for a sketch on the laptop (no ESP32 toolchain needed):
  - like the Arduino builder, inserts prototypes of all functions right before the first function
  - compiles the whole sketch as C++ (g++ -std=gnu++2a -Wall) against small stand-ins for WiFi/Serial/ESP
Catches C++ errors and prototype-order problems; it does not check the real ESP32 libraries.
Usage: python test_arduino_compile.py path/to/sketch.ino
"""
import os, re, subprocess, sys, tempfile

STUB = r"""
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <string>
typedef uint8_t byte;
struct String { std::string s; String(const char* c=""):s(c){} String(unsigned long v):s(std::to_string(v)){}
  const char* c_str() const { return s.c_str(); } String operator+(const String& o) const { String r; r.s=s+o.s; return r; } };
struct IPAddress { String toString() const { return String("10.0.0.1"); } };
struct SerialT { void begin(long){} void print(const char*){} void println(const char* s=""){} int printf(const char* f, ...){ return 0; } } Serial;
struct WiFiClient { bool connect(const char*, int){ return true; } bool connected(){ return true; } int available(){ return 0; }
  int read(uint8_t*, int){ return 0; } size_t write(const uint8_t*, size_t n){ return n; } void stop(){} void setNoDelay(bool){} };
enum { WIFI_STA = 1, WL_CONNECTED = 3 };
struct WiFiT { void mode(int){} void begin(const char*){} int status(){ return WL_CONNECTED; } IPAddress localIP(){ return IPAddress(); } } WiFi;
struct ESPT { uint32_t getFreeHeap(){ return 300000; } } ESP;
static inline uint32_t millis(){ return 0; } static inline uint32_t micros(){ return 0; } static inline void delay(int){}
static inline uint32_t esp_random(){ return 1234; }
"""

src = open(sys.argv[1]).read()
src = re.sub(r"#include <(WiFi|Arduino)\.h>", "", src)
# collect top-level function definitions (lines starting at column 0 with "type name(...) {")
sig = re.compile(r"^((?:static\s+)?[A-Za-z_][\w\s\*]*?\b([A-Za-z_]\w*)\s*\(([^;{}]*)\))\s*\{", re.M)
funcs = [m for m in sig.finditer(src) if m.group(2) not in ("if", "for", "while", "switch")]
protos = "".join(m.group(1) + ";\n" for m in funcs)
first = funcs[0].start()
code = STUB + src[:first] + "\n// --- auto prototypes (Arduino style) ---\n" + protos + src[first:]
code += "\nint main(){ setup(); loop(); return 0; }\n"
tmp = tempfile.mkdtemp()
f = os.path.join(tmp, "sketch.cpp")
open(f, "w").write(code)
r = subprocess.run(["c++", "-std=gnu++2a", "-Wall", "-Wno-unused-function", "-Wno-unused-variable", "-fsyntax-only", f],
                   capture_output=True, text=True)
errors = [l for l in r.stderr.splitlines() if "error" in l]
print(f"{len(funcs)} functions, prototypes inserted before line {src[:first].count(chr(10)) + 1}")
print("COMPILE OK" if r.returncode == 0 else "COMPILE FAILED:\n" + "\n".join(errors[:20]))

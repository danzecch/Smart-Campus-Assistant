"""The C++ that runs on the ESP32 (room_node.ino CORE block) must give the same boxes as board_logic.py.
Compiled on the host with g++ and fed the same 160x120 frames. Skipped if there is no g++."""
import os
import shutil
import subprocess
import sys

import cv2
import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
BOARD = os.path.join(os.path.dirname(HERE), "board")
sys.path.insert(0, BOARD)
sys.path.insert(0, HERE)
import board_logic as B  # noqa: E402
from test_finder import M  # noqa: E402

W, H = 160, 120
DATA = os.path.join(os.path.dirname(HERE), "testdata")
pytestmark = pytest.mark.skipif(shutil.which("g++") is None, reason="no g++")

SHIM = """#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
const int W = 160, H = 120, BLOCK = 4, THRESH = 28, MIN_BLOCKS = 3;
"""
MAIN = """
int main(int argc, char** argv) {
  static uint8_t a[W * H], b[W * H];
  FILE* f = fopen(argv[1], "rb"); fread(a, 1, W * H, f); fclose(f);
  f = fopen(argv[2], "rb"); fread(b, 1, W * H, f); fclose(f);
  int out[MAX_ITEMS][4]; int n = changedBoxes(a, b, out);
  for (int k = 0; k < n; k++) printf("%d %d %d %d\\n", out[k][0], out[k][1], out[k][2], out[k][3]);
  return 0;
}
"""


def core_text(name="room_node.ino"):
    s = open(os.path.join(BOARD, name)).read()
    return s[s.index("// ---- CORE BEGIN"):s.index("// ---- CORE END")]


@pytest.fixture(scope="module")
def exe(tmp_path_factory):
    d = tmp_path_factory.mktemp("cpp")
    src = d / "core.cpp"
    src.write_text(SHIM + core_text() + MAIN)
    out = d / "core"
    r = subprocess.run(["g++", "-O2", "-Wall", "-o", str(out), str(src)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return str(out), d


def run_cpp(exe, ref, cur):
    path, d = exe
    (d / "a.raw").write_bytes(bytes(ref))
    (d / "b.raw").write_bytes(bytes(cur))
    out = subprocess.run([path, str(d / "a.raw"), str(d / "b.raw")], capture_output=True, text=True).stdout.split("\n")
    return [tuple(int(v) for v in ln.split()) for ln in out if ln.strip()]


def gray(img):
    return cv2.GaussianBlur(cv2.cvtColor(cv2.resize(img, (W, H), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY), (3, 3), 0).tobytes()


def room(seed=1):
    rng = np.random.default_rng(seed)
    return cv2.GaussianBlur(rng.integers(50, 190, (H, W, 3), dtype=np.uint8), (0, 0), 3)


def same(exe, ref, cur):
    py = B.changed_boxes(ref, cur, W, H)
    assert run_cpp(exe, ref, cur) == py
    return py


def test_core_block_has_no_arduino_only_calls():
    assert "Serial" not in core_text() and "WiFi" not in core_text()


def test_empty_and_identical_frames(exe):
    g = gray(room())
    assert same(exe, g, g) == []


def test_one_item(exe):
    r = room(); c = r.copy(); cv2.rectangle(c, (60, 50), (95, 80), (10, 10, 240), -1)
    assert len(same(exe, gray(r), gray(c))) == 1


def test_two_and_four_items_largest_first(exe):
    r = room(2); c = r.copy()
    cv2.rectangle(c, (10, 10), (30, 30), (0, 0, 250), -1)
    cv2.rectangle(c, (100, 70), (150, 110), (250, 250, 0), -1)
    boxes = same(exe, gray(r), gray(c))
    assert len(boxes) == 2 and boxes[0][2] * boxes[0][3] >= boxes[1][2] * boxes[1][3]
    for (x0, y0, x1, y1) in [(10, 80, 30, 100), (120, 10, 145, 30)]:
        cv2.rectangle(c, (x0, y0), (x1, y1), (20, 250, 20), -1)
    assert len(same(exe, gray(r), gray(c))) == 4


def test_lights_on_off_and_gradient_give_nothing(exe):
    r = room(3)
    for gain, add in ((1.0, 60), (0.5, 0), (1.3, -20)):
        c = np.clip(r.astype(np.float32) * gain + add, 0, 255).astype(np.uint8)
        assert same(exe, gray(r), gray(c)) == []
    xs = np.linspace(0, 70, W, dtype=np.float32)[None, :, None]
    c = np.clip(r.astype(np.float32) + xs, 0, 255).astype(np.uint8)
    assert same(exe, gray(r), gray(c)) == []


def test_item_found_when_lights_also_changed(exe):
    r = room(4); c = np.clip(r.astype(np.int16) + 50, 0, 255).astype(np.uint8)
    cv2.rectangle(c, (70, 40), (100, 75), (0, 0, 0), -1)
    assert len(same(exe, gray(r), gray(c))) == 1


def test_real_test_scenes_match(exe):
    n = 0
    for s in M["scenes"]:
        base = cv2.imread(os.path.join(DATA, s["base"]))
        photo = cv2.imread(os.path.join(DATA, s["photo"]))
        if base is None or photo is None:
            continue
        same(exe, gray(base), gray(photo)); n += 1
    assert n >= 3


def test_random_noise_frames_match(exe):
    rng = np.random.default_rng(9)
    for _ in range(25):
        r = rng.integers(0, 256, W * H, dtype=np.uint8).tobytes()
        c = bytearray(r)
        for _ in range(rng.integers(0, 4)):
            x, y = int(rng.integers(0, W - 30)), int(rng.integers(0, H - 30))
            w, h = int(rng.integers(8, 30)), int(rng.integers(8, 30))
            for yy in range(y, y + h):
                for xx in range(x, x + w):
                    c[yy * W + xx] = int(rng.integers(0, 256))
        same(exe, r, bytes(c))

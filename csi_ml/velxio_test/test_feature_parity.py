"""
Checks that the C model code inside the sketch (between CSI_FEATURE_BEGIN/END) gives the
same feature as the Python reference, and that the 30-s room decision is still right on the
int16 replay data.

Usage: python test_feature_parity.py   (run from anywhere; needs a C compiler `cc`)
"""
import os, re, subprocess, tempfile, ctypes, json
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
INO = os.path.join(HERE, "xiao_csi_presence", "xiao_csi_presence.ino")
if not os.path.exists(INO):  # the old HTTP sketch was not imported; the MQTT sketch has the same CSI_FEATURE block
    INO = os.path.join(HERE, "xiao_csi_mqtt", "xiao_csi_mqtt.ino")
DATA = os.path.join(HERE, "replay_data")
LABEL = {"empty_a": 0, "occupied_a": 1, "empty_b": 0, "occupied_b": 1}


def build_c_lib():
    src = open(INO).read()
    block = re.search(r"// ==== CSI_FEATURE_BEGIN ====(.*)// ==== CSI_FEATURE_END ====", src, re.S).group(1)
    c = ("#include <stdint.h>\n#include <math.h>\n" + block +
         "\nfloat run_window(const int16_t* d, float* prob) {\n"
         "  static csi_window_t w; csi_window_reset(&w);\n"
         "  for (int p = 0; p < CSI_WIN; p++) csi_window_add(&w, d + p * CSI_SUBC);\n"
         "  float f = csi_feature(&w); *prob = csi_prob(f); return f;\n}\n"
         "float run_window_g49(const int16_t* d, float* prob) {\n"
         "  static csi_window_t w; csi_window_reset(&w);\n"
         "  for (int p = 0; p < CSI_WIN; p++) csi_window_add_grouped(&w, d + p * CSI_GROUPS);\n"
         "  float f = csi_feature(&w); *prob = csi_prob(f); return f;\n}\n")
    tmp = tempfile.mkdtemp()
    cpath, lib = os.path.join(tmp, "f.c"), os.path.join(tmp, "f.so")
    open(cpath, "w").write(c)
    subprocess.run(["cc", "-O2", "-shared", "-fPIC", "-o", lib, cpath, "-lm"], check=True)
    L = ctypes.CDLL(lib)
    L.run_window.restype = ctypes.c_float
    L.run_window.argtypes = [ctypes.POINTER(ctypes.c_int16), ctypes.POINTER(ctypes.c_float)]
    L.run_window_g49.restype = ctypes.c_float
    L.run_window_g49.argtypes = [ctypes.POINTER(ctypes.c_int16), ctypes.POINTER(ctypes.c_float)]
    return L


def py_feature(w):
    """Reference: same as experiment_v2.py feature f3 (w: 40 x 980 float magnitudes)."""
    g = w.reshape(40, 49, 20).mean(-1)
    g = g - g.mean(0)
    P = np.abs(np.fft.rfft(g, axis=0)) ** 2
    return float(np.log(np.median(P[1:7].sum(0) / (P[10:].sum(0) + 1e-6))))


def main():
  L = build_c_lib()
  summary = {}
  for name, lab in LABEL.items():
    q = np.fromfile(os.path.join(DATA, f"{name}.i16"), dtype="<i2").reshape(-1, 980)
    n = len(q) // 40
    fc, fp, probs = [], [], []
    for i in range(n):
        blk = np.ascontiguousarray(q[i * 40:(i + 1) * 40])
        pr = ctypes.c_float()
        fc.append(L.run_window(blk.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)), ctypes.byref(pr)))
        probs.append(pr.value)
        fp.append(py_feature(blk.astype(np.float64) / 10.0))
    fc, fp, probs = map(np.array, (fc, fp, probs))
    win_acc = np.mean((probs > 0.5) == lab)
    k = len(probs) // 15
    dec = probs[:k * 15].reshape(k, 15).mean(1) > 0.5
    summary[name] = dict(windows=n, max_abs_diff_C_vs_py=float(np.abs(fc - fp).max()),
                         window_acc=round(float(win_acc), 3), decisions_30s=int(k),
                         decisions_correct=int((dec == lab).sum()))
    print(f"{name:11s} windows={n:4d}  C-vs-Python max diff={np.abs(fc - fp).max():.2e}  "
          f"2s-window acc={win_acc:.3f}  30s decisions correct {int((dec == lab).sum())}/{k}")

  ok = all(v["max_abs_diff_C_vs_py"] < 1e-3 for v in summary.values())
  print("PARITY", "OK" if ok else "MISMATCH")
  json.dump(summary, open(os.path.join(HERE, "parity_results.json"), "w"), indent=1)


if __name__ == "__main__":
    main()

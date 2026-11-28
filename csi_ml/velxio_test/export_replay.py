"""
Export the CSI magnitude recordings as compact replay files for the replay server.

Format: raw little-endian int16, 980 values per packet, value = round(magnitude * 10).
(x10 keeps one decimal; max magnitude ~388 -> 3880, fits int16.)

Usage: python export_replay.py <cleaned_data_dir> <out_dir>
"""
import sys, os
import numpy as np
import pandas as pd

SRC, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
FILES = {"empty_a": "NebiEmpty10Minmagnitude.csv", "occupied_a": "Nebi1Person10Minmagnitude.csv",
         "empty_b": "NebiEmty3Minmagnitude.csv", "occupied_b": "Nebi1Person3Minmagnitude.csv"}

for name, fn in FILES.items():
    a = pd.read_csv(os.path.join(SRC, fn), engine="pyarrow").apply(pd.to_numeric, errors="coerce")
    a = a.dropna().to_numpy(np.float32)
    assert a.shape[1] == 980, a.shape
    q = np.clip(np.round(a * 10), -32768, 32767).astype("<i2")
    q.tofile(os.path.join(OUT, f"{name}.i16"))
    print(f"{name}: {a.shape[0]} packets ({a.shape[0] / 20:.0f} s) -> {q.nbytes / 1e6:.1f} MB")

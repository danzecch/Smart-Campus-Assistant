"""
CSI presence detection, v2: noise-robust features + optional empty-room calibration
+ room decisions over longer horizons.

Why v2: in v1 every model scored ~50% across sessions because each recording has its
own packet-noise floor (empty10 is noisier than empty3), so models learned the session,
not the person. Smoothing over 0.25 s removes most packet noise while keeping body motion.

Usage: python experiment_v2.py <cache_dir_with_npy> <results_dir>
"""
import sys, json, pickle, time
import numpy as np
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.svm import SVC
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.metrics import balanced_accuracy_score

CACHE, OUT = sys.argv[1], sys.argv[2]
FS, WIN, SMOOTH = 20, 40, 5          # 20 pkt/s, 2-s windows, 0.25-s moving average
TRAIN_STRIDE, TEST_STRIDE = 10, 40
CALIB_S = 30                          # seconds of known-empty room used for calibration
HORIZONS = {"2s": 1, "10s": 5, "30s": 15, "60s": 30}   # in test windows
LABEL = {"empty10": 0, "person10": 1, "empty3": 0, "person3": 1}
PAIRS = {"10min": ("empty10", "person10"), "3min": ("empty3", "person3")}
SPLITS = {"A: train10 -> test3": ("10min", "3min"), "B: train3 -> test10": ("3min", "10min")}

raw = {(s, k): np.load(f"{CACHE}/{s}_{k}.npy") for s in LABEL for k in ("mag", "phase")}


def moving_avg(a, k=SMOOTH):
    c = np.cumsum(a, 0, dtype=np.float64)
    return ((c[k:] - c[:-k]) / k).astype(np.float32)


def window_features(a, kind, stride):
    """a: (packets, 980). Returns (n_windows, 5) features, each computable on an MCU."""
    if kind == "phase":
        a = a - a.mean(1, keepdims=True)              # remove per-packet common phase offset
    sm = moving_avg(a)
    idx = np.arange(0, len(sm) - WIN + 1, stride)
    feats = []
    for i in idx:
        w_s = sm[i:i + WIN]                            # smoothed
        w_r = a[i:i + WIN]                             # raw
        sd_s = w_s.std(0)                              # per-subcarrier fluctuation (body motion)
        mean = np.abs(w_r.mean(0)) + 1e-6
        # spectral ratio on 49 subcarrier groups: slow (0.5-3 Hz) vs fast (5-10 Hz) energy
        g = w_r.reshape(WIN, 49, -1).mean(-1)
        g = g - g.mean(0)
        P = np.abs(np.fft.rfft(g, axis=0)) ** 2        # freq step = 0.5 Hz
        slow, fast = P[1:7].sum(0), P[10:].sum(0) + 1e-6
        feats.append([sd_s.mean(),                     # f0 smoothed fluctuation
                      np.median(sd_s),                 # f1 robust version
                      (sd_s / mean).mean() if kind == "mag" else sd_s.max(),  # f2 relative
                      np.log(np.median(slow / fast)),  # f3 self-normalising band ratio
                      w_r.std(0).mean()])              # f4 raw fluctuation (noise-sensitive)
    return np.array(feats, np.float32)


FEATURE_SETS = {"smooth-sd(1)": [0], "robust(4)": [0, 1, 2, 3], "all(5)": [0, 1, 2, 3, 4],
                "band-ratio(1)": [3], "raw-sd(1)": [4]}


def session_feats(sess, kind, stride, calib):
    """Features for one recording. With calib, divide by the median of the first CALIB_S
    seconds of that recording pair's EMPTY session (those seconds are not evaluated)."""
    def f(s, k):
        return window_features(raw[(s, k)], k, stride)
    kinds = ["mag", "phase"] if kind == "both" else [kind]
    X = np.concatenate([f(sess, k) for k in kinds], 1)
    skip = 0
    if calib:
        pair_empty = "empty10" if sess.endswith("10") else "empty3"
        C = np.concatenate([f(pair_empty, k) for k in kinds], 1)
        n_cal = int(CALIB_S * FS / stride)
        base = np.median(C[:n_cal], 0)
        # ratio for magnitudes of fluctuation; difference for the log band-ratio
        X = X.copy()
        for j in range(X.shape[1]):
            X[:, j] = X[:, j] - base[j] if j % 5 == 3 else X[:, j] / (abs(base[j]) + 1e-6)
        if sess == pair_empty:
            skip = n_cal                                # don't evaluate on calibration data
    return X[skip:]


class Threshold:
    """Single-feature threshold, picked to maximise balanced accuracy on training data."""
    def fit(self, X, y):
        x = X[:, 0]
        cands = np.quantile(x, np.linspace(0.01, 0.99, 197))
        scores = [balanced_accuracy_score(y, (x > t).astype(int)) for t in cands]
        self.t = cands[int(np.argmax(scores))]
        return self

    def predict_proba(self, X):
        p = (X[:, 0] > self.t).astype(float)
        return np.stack([1 - p, p], 1)


def models(n_feat):
    m = {"LogReg": make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)),
         "SVM-RBF": make_pipeline(StandardScaler(), SVC()),
         "RandomForest": RandomForestClassifier(200, max_depth=8, min_samples_leaf=5,
                                                n_jobs=-1, random_state=0),
         "HistGB": HistGradientBoostingClassifier(max_iter=150, max_depth=4, random_state=0),
         "MLP": make_pipeline(StandardScaler(), MLPClassifier((16, 8), max_iter=600,
                                                              early_stopping=True, random_state=0))}
    if n_feat == 1:
        m = {"Threshold": Threshold(), **m}
    return m


def proba(model, X):
    if hasattr(model, "predict_proba"):
        return model.predict_proba(X)[:, 1]
    return (model.predict(X) > 0.5).astype(float)       # SVC without probabilities


def horizon_scores(p_by_sess):
    out = {}
    for h, n in HORIZONS.items():
        yp, yt = [], []
        for lab, p in p_by_sess:
            k = len(p) // n
            yp += list((p[:k * n].reshape(k, n).mean(1) > 0.5).astype(int))
            yt += [lab] * k
        out[h] = round(balanced_accuracy_score(yt, yp), 4)
    return out


results = []
for split, (tr_pair, te_pair) in SPLITS.items():
    for kind in ("mag", "phase", "both"):
        for calib in (False, True):
            Ftr = {s: session_feats(s, kind, TRAIN_STRIDE, calib) for s in PAIRS[tr_pair]}
            Fte = {s: session_feats(s, kind, TEST_STRIDE, calib) for s in PAIRS[te_pair]}
            for fname, cols in FEATURE_SETS.items():
                cols_k = cols if kind != "both" else cols + [c + 5 for c in cols]
                Xtr = np.concatenate([Ftr[s][:, cols_k] for s in Ftr])
                ytr = np.concatenate([np.full(len(Ftr[s]), LABEL[s]) for s in Ftr])
                for mname, model in models(len(cols_k)).items():
                    model.fit(Xtr, ytr)
                    p_by = [(LABEL[s], proba(model, Fte[s][:, cols_k])) for s in Fte]
                    hs = horizon_scores(p_by)
                    r = dict(split=split, data=kind, calib=calib, features=fname, model=mname,
                             **{f"acc_{h}": v for h, v in hs.items()},
                             size_kb=round(len(pickle.dumps(model)) / 1024, 1))
                    results.append(r)
            print(f"done {split} {kind} calib={calib}", flush=True)

json.dump(results, open(f"{OUT}/results_v2.json", "w"), indent=1)

# ---- summary: rank configs by the WORSE of the two splits (must generalise both ways) ----
from collections import defaultdict
agg = defaultdict(dict)
for r in results:
    key = (r["data"], r["calib"], r["features"], r["model"])
    agg[key][r["split"][0]] = r
rows = []
for key, d in agg.items():
    if len(d) == 2:
        rows.append((min(d["A"]["acc_2s"], d["B"]["acc_2s"]), min(d["A"]["acc_30s"], d["B"]["acc_30s"]),
                     min(d["A"]["acc_60s"], d["B"]["acc_60s"]), key, d))
rows.sort(key=lambda x: (x[1], x[0]), reverse=True)
print("\nTOP 25 (worst-of-both-splits accuracy)   2s-window | 30s decision | 60s decision")
for a2, a30, a60, key, d in rows[:25]:
    print(f"  {key[0]:5s} calib={str(key[1]):5s} {key[2]:14s} {key[3]:12s}  {a2:.3f} | {a30:.3f} | {a60:.3f}"
          f"   (A30={d['A']['acc_30s']:.3f} B30={d['B']['acc_30s']:.3f}) {d['A']['size_kb']}kB")
print("\nBEST PER DATA TYPE (30s decision, worst split):")
for kind in ("mag", "phase", "both"):
    best = max((x for x in rows if x[3][0] == kind), key=lambda x: (x[1], x[0]))
    print(f"  {kind:5s}: {best[1]:.3f} (2s {best[0]:.3f})  via {best[3][1:]}")

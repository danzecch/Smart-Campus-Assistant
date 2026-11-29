from __future__ import annotations

"""Learn by example: every item a person saves (with a category) becomes a labelled fingerprint.
A new photo is matched to the nearest fingerprints (cosine similarity). Runs on the laptop, no network, no key.
"""
import json
import os

import numpy as np

SAME_ITEM = 0.62      # at least this similar: it is (nearly) the same object seen before
CLASS_LEVEL = 0.50    # similar enough to vote when the margin to other labels is clear
MARGIN = 0.08


class ExampleStore:
    def __init__(self, root: str):
        os.makedirs(root, exist_ok=True)
        self.path = os.path.join(root, "examples.jsonl")
        self.labels: list[str] = []
        vecs = []
        if os.path.exists(self.path):
            for line in open(self.path):
                try:
                    r = json.loads(line)
                    vecs.append(np.asarray(r["v"], np.float32))
                    self.labels.append(r["label"])
                except (ValueError, KeyError):
                    continue
        self.mat = np.stack(vecs) if vecs else np.zeros((0, 0), np.float32)

    def count(self) -> int:
        return len(self.labels)

    def add(self, label: str, vec: np.ndarray):
        v = np.asarray(vec, np.float32)
        with open(self.path, "a") as f:
            f.write(json.dumps({"label": label, "v": [round(float(x), 5) for x in v]}) + "\n")
        self.labels.append(label)
        self.mat = v[None] if self.mat.size == 0 else np.vstack([self.mat, v])

    def predict(self, vec: np.ndarray) -> tuple[str | None, float]:
        """(label, similarity) or (None, best similarity)."""
        if not self.labels:
            return None, 0.0
        sims = self.mat @ np.asarray(vec, np.float32)
        best: dict[str, float] = {}
        for lab, s in zip(self.labels, sims):
            best[lab] = max(best.get(lab, -1.0), float(s))
        ranked = sorted(best.items(), key=lambda t: -t[1])
        top, s1 = ranked[0]
        s2 = ranked[1][1] if len(ranked) > 1 else -1.0
        if s1 >= SAME_ITEM and s1 - s2 >= 0.02:
            return top, s1
        if s1 >= CLASS_LEVEL and s1 - s2 >= MARGIN:
            return top, s1
        return None, max(s1, 0.0)

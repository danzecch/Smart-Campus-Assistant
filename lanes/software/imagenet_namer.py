from __future__ import annotations

"""Local second opinion for naming a kiosk item: a small ImageNet classifier (YOLOv8s-cls, ONNX, 25 MB, no network).

Good on big close-up items it knows (sunglasses, umbrella, bottles, laptops, bags). Weak on odd shapes, so it only
answers when the mapped classes add up to at least MIN_P, otherwise it returns None (the person picks).
"""
import json
import os

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
MIN_P = 0.25

GROUPS = {
    "glasses": ["sunglass", "sunglasses"],
    "umbrella": ["umbrella"],
    "bag": ["backpack", "purse", "plastic_bag", "mailbag", "sleeping_bag"],
    "bottle": ["water_bottle", "pop_bottle", "beer_bottle", "wine_bottle", "pill_bottle", "water_jug", "whiskey_jug"],
    "cup": ["coffee_mug", "cup", "coffeepot", "teapot", "measuring_cup", "cocktail_shaker", "milk_can"],
    "laptop": ["laptop", "notebook"],
    "phone": ["cellular_telephone", "dial_telephone", "pay-phone"],
    "book": ["book_jacket", "comic_book", "binder"],
    "pen": ["fountain_pen", "ballpoint", "pencil_box"],
    "wallet": ["wallet"],
    "jacket": ["jersey", "sweatshirt", "trench_coat", "fur_coat", "lab_coat", "cardigan", "poncho"],
}


class ImageNetNamer:
    def __init__(self, path: str = os.path.join(HERE, "models", "yolov8s-cls.onnx")):
        import onnxruntime as ort

        self.sess = ort.InferenceSession(path, providers=["CPUExecutionProvider"])
        self.inp = self.sess.get_inputs()[0].name
        names = json.load(open(os.path.join(HERE, "models", "imagenet_names.json")))
        idx = {v: int(k) for k, v in names.items()}
        self.groups = {lab: [idx[c] for c in cls if c in idx] for lab, cls in GROUPS.items()}

    def _run(self, img: np.ndarray):
        x = cv2.resize(img, (224, 224))[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255.0
        return self.sess.run(None, {self.inp: x})  # [probs (1, 1000), features (1, 1280)]

    def probs(self, img: np.ndarray) -> np.ndarray:
        return self._run(img)[0][0]

    def embed(self, img: np.ndarray) -> np.ndarray:
        """Unit length fingerprint of the picture (1280 numbers) for matching against taught examples."""
        f = self._run(img)[1][0]
        return f / (np.linalg.norm(f) + 1e-9)

    def name(self, img: np.ndarray, min_p: float = MIN_P) -> tuple[str | None, float]:
        p = self.probs(img)
        best = max(((lab, float(p[ix].sum())) for lab, ix in self.groups.items()), key=lambda t: t[1])
        return (best[0], best[1]) if best[1] >= min_p else (None, best[1])

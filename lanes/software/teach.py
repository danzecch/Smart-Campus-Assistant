"""Teach the kiosk from photos: put pictures in folders named like the category, then run

    python3 lanes/software/teach.py photos/            (photos/cup/*.jpg, photos/umbrella/*.jpg, ...)

Photos are used as they are (faces hidden first) and never copied. Start the kiosk afterwards."""
import os
import sys

import cv2

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import finder as F  # noqa: E402
from fewshot import ExampleStore  # noqa: E402
from imagenet_namer import ImageNetNamer  # noqa: E402


def teach(photos_dir: str, data_dir: str, namer=None) -> int:
    namer = namer or ImageNetNamer()
    store = ExampleStore(data_dir)
    n = 0
    for label in sorted(os.listdir(photos_dir)):
        d = os.path.join(photos_dir, label)
        if not os.path.isdir(d):
            continue
        for fn in sorted(os.listdir(d)):
            img = cv2.imread(os.path.join(d, fn))
            if img is None:
                continue
            store.add(label, namer.embed(F.blur_faces(img)))
            n += 1
    return n


if __name__ == "__main__":
    data = os.path.join(HERE, "kiosk_data")
    print(teach(sys.argv[1], data), "examples learned ->", data)

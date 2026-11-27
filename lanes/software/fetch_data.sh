#!/usr/bin/env bash
# Download real photos (COCO128, 7 MB, from GitHub) and rebuild lanes/software/testdata.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p .cache && cd .cache
[ -d coco128 ] || { curl -L -o coco128.zip https://github.com/ultralytics/assets/releases/download/v0.0.0/coco128.zip; unzip -q coco128.zip; }
cd ..
python3 make_scenes.py .cache/coco128

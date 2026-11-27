#!/usr/bin/env bash
# Plays the three demo beats headless, checks them, and builds lanes/demo/dist/index.html.
# Open lanes/demo/dist/index.html in Chrome to run the demo by hand.
cd "$(dirname "$0")" && python3 check_site.py

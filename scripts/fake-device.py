#!/usr/bin/env python3
"""Pretend hardware. Creates a virtual serial port so the software lane can run with no board.

Usage:
  python3 scripts/fake-device.py                 # prints the port path, streams "temp,hum,dist" lines at 10 Hz
  python3 scripts/fake-device.py --stdout        # print lines to the terminal instead (for tests and piping)
  python3 scripts/fake-device.py --fields a,b,c --hz 20 --glitch 0.02 --count 50

Read it like a real board: pyserial Serial(<path printed>, 115200). Edit gen() to match the real data format.
--glitch adds random garbage lines (a real board does this), so the parser gets tested.
Replace with the real port as soon as the board works. Mark it as simulated in SPEC.md (real vs simulated table).
"""
import argparse, math, os, pty, random, sys, time


def gen(fields, t):
    return ",".join(f"{50 + 20 * math.sin(t + i) + random.uniform(-1, 1):.2f}" for i in range(len(fields)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fields", default="temp,hum,dist")
    ap.add_argument("--hz", type=float, default=10)
    ap.add_argument("--glitch", type=float, default=0.0, help="probability of a garbage line")
    ap.add_argument("--count", type=int, default=0, help="stop after N lines (0 = forever)")
    ap.add_argument("--stdout", action="store_true")
    a = ap.parse_args()
    fields = a.fields.split(",")
    out = sys.stdout
    if not a.stdout:
        master, slave = pty.openpty()
        print(f"fake device on {os.ttyname(slave)}", flush=True)
    n, t0 = 0, time.time()
    while a.count == 0 or n < a.count:
        line = "#%$garbage" if random.random() < a.glitch else gen(fields, time.time() - t0)
        if a.stdout:
            out.write(line + "\n"); out.flush()
        else:
            os.write(master, (line + "\r\n").encode())
        n += 1
        time.sleep(1 / a.hz)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass

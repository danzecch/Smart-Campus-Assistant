"""
Laptop stand-in for xiao_csi_mqtt.ino: same MQTT topics, same C model code (compiled from the sketch).
Usage: python sim_mqtt_device.py <topic> [--seconds 60] [--host broker.emqx.io]
"""
import argparse, ctypes, json, secrets, struct, time
import numpy as np
import paho.mqtt.client as mqtt
from test_feature_parity import build_c_lib

ap = argparse.ArgumentParser()
ap.add_argument("topic")
ap.add_argument("--seconds", type=float, default=60)
ap.add_argument("--host", default="broker.hivemq.com")
a = ap.parse_args()

L = build_c_lib()
hist, n = [], {"rx": 0}


def on_connect(cl, u, f, rc, p=None):
    cl.subscribe(f"{a.topic}/csi")
    cl.publish(f"{a.topic}/hello", "stand-in board online")


def on_message(cl, u, msg):
    if len(msg.payload) != 4 + 40 * 49 * 2:
        return
    seq = struct.unpack("<I", msg.payload[:4])[0]
    blk = np.frombuffer(msg.payload[4:], dtype="<i2").copy()
    pr = ctypes.c_float()
    feat = L.run_window_g49(blk.ctypes.data_as(ctypes.POINTER(ctypes.c_int16)), ctypes.byref(pr))
    hist.append(pr.value); del hist[:-15]
    p30 = sum(hist) / len(hist)
    occ = (1 if p30 > 0.5 else 0) if len(hist) >= 5 else -1
    cl.publish(f"{a.topic}/result", json.dumps(dict(room="Z.1.09", seq=seq, feature=feat, p=pr.value, p30=p30,
                                                     occupied=occ, cpu_us=0, heap=0)))
    n["rx"] += 1


c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="sim-board-" + secrets.token_hex(4))
c.on_connect, c.on_message = on_connect, on_message
c.connect(a.host, 1883, 30)
c.loop_start()
time.sleep(a.seconds)
c.loop_stop(); c.disconnect()
print(f"stand-in board received {n['rx']} CSI windows in {a.seconds:.0f} s")

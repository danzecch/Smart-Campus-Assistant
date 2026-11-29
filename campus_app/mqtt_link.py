"""
MQTT link between the website and the board, through a public broker (no tunnel needed).

Topics (MQTT_TOPIC is a long random name, set in .env and in the sketch):
  <topic>/csi     website -> board   every 2 s: 4-byte seq (uint32 little-endian) + 40 x 49 int16 (3920 bytes)
  <topic>/result  board -> website   JSON: {"room","seq","feature","p","p30","occupied","cpu_us","heap"}
  <topic>/hello   board -> website   text, sent when the board connects
"""
import json, os, secrets, struct, threading, time
from datetime import datetime

try:
    import paho.mqtt.client as mqtt
except ImportError:          # website still works without MQTT (HTTP endpoints stay available)
    mqtt = None

PACE_S = float(os.getenv("MQTT_PACE", "2.0"))   # one 2-s window every 2 s = real time
state = {"enabled": False, "connected": False, "published": 0, "results": 0, "last_result": None,
         "last_hello": None, "error": None}


def topic():
    return os.getenv("MQTT_TOPIC", "")


def status():
    s = dict(state)
    s.update(host=os.getenv("MQTT_HOST", "broker.hivemq.com"), port=int(os.getenv("MQTT_PORT", "1883")), topic=topic())
    lr = state["last_result"]
    s["board_online"] = bool(lr and time.time() - lr < 15)
    s["last_result"] = datetime.fromtimestamp(lr).strftime("%H:%M:%S") if lr else None
    return s


def start(next_window, handle_result, enabled=True):
    if not (enabled and mqtt and topic()):
        state["error"] = "disabled (no paho-mqtt, no MQTT_TOPIC in .env, or no replay data)"
        return
    if topic().endswith("CHANGE-ME"):   # public broker: a shared default topic would mix strangers' messages in
        state["error"] = "disabled: set your own random MQTT_TOPIC in .env (see .env.example)"
        return
    state["enabled"] = True
    base = topic()
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"campus-web-{secrets.token_hex(4)}")

    def on_connect(cl, userdata, flags, rc, props=None):
        state["connected"] = not rc.is_failure
        state["error"] = None if state["connected"] else str(rc)
        cl.subscribe([(f"{base}/result", 0), (f"{base}/hello", 0)])

    def on_disconnect(cl, userdata, flags, rc, props=None):
        state["connected"] = False

    def on_message(cl, userdata, msg):
        if msg.topic.endswith("/hello"):
            state["last_hello"] = datetime.now().strftime("%H:%M:%S")
            return
        try:
            r = json.loads(msg.payload.decode())
        except ValueError:
            return
        state["results"] += 1
        state["last_result"] = time.time()
        r.setdefault("dl_ms", 0)
        try:
            handle_result(r)
        except Exception as e:  # noqa: BLE001 – never kill the MQTT thread
            state["error"] = f"result handling: {e}"

    c.on_connect, c.on_disconnect, c.on_message = on_connect, on_disconnect, on_message
    c.reconnect_delay_set(1, 10)
    c.connect_async(os.getenv("MQTT_HOST", "broker.hivemq.com"), int(os.getenv("MQTT_PORT", "1883")), keepalive=30)
    c.loop_start()

    def pump():                     # stream CSI windows at real-time pace
        nxt = time.time()
        while True:
            nxt += PACE_S
            if state["connected"]:
                seq, sc, data = next_window("g49")
                c.publish(f"{base}/csi", struct.pack("<I", seq) + data, qos=0)
                state["published"] += 1
            time.sleep(max(0.0, nxt - time.time()))
            if time.time() - nxt > 5 * PACE_S:   # fell far behind (sleep/suspend): resync
                nxt = time.time()

    threading.Thread(target=pump, daemon=True, name="mqtt-csi-pump").start()

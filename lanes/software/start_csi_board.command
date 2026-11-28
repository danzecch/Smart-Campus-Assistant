#!/bin/bash
# Double-click: starts the stand-in CSI board (same C model as the ESP32 sketch, csi_ml/velxio_test/sim_mqtt_device.py).
# The campus website streams recorded Wi-Fi CSI over MQTT; this answers with the room decision, so /admin shows "board online".
# SIMULATED board on this Mac. Leave the window open. Stop it with Ctrl+C or by closing the window.
cd "$(dirname "$0")/../.." || exit 1
ENVF=campus_app/.env
get() { grep -E "^$1=" "$ENVF" | head -1 | cut -d= -f2- | tr -d '\r\"' ; }
TOPIC=$(get MQTT_TOPIC); HOST=$(get MQTT_HOST); HOST=${HOST:-broker.hivemq.com}
if [ -z "$TOPIC" ]; then echo "MQTT_TOPIC is empty in campus_app/.env. Ask the teammate for it."; read -r -p "Press Enter"; exit 1; fi
cd csi_ml/velxio_test || exit 1
while true; do
  ../../.venv/bin/python sim_mqtt_device.py "$TOPIC" --host "$HOST" --seconds 86400
  echo "stand-in board stopped, restarting in 3 s"; sleep 3
done

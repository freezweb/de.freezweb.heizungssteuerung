#!/bin/sh
set -eu

base="${1:-http://10.1.20.191}"
work="/tmp/ai-watermeter-status"
mkdir -p "$work"

echo "== status =="
for p in /statusflow /sysinfo /uptime /rssi /date; do
  echo "-- $p"
  curl -m 10 -sS "$base$p" || true
  printf '\n'
done

echo "== values =="
curl -m 15 -sS "$base/value?all=true" || true
printf '\n'

echo "== metrics =="
if curl -m 15 -sS "$base/metrics" -o "$work/metrics.txt"; then
  grep -E 'zaehlerstand|flow_error|flow_value|flow_raw_value|flow_pre_value' "$work/metrics.txt" || true
fi

echo "== log errors =="
if curl -m 12 -sS "$base/log" -o "$work/log.txt"; then
  grep -niE 'panic|exception|error|failed|crash|Starting Flow|Round|Status:|TFLITE|PSRAM|SDCARD' "$work/log.txt" | tail -n 120 || true
  echo "== log tail =="
  tail -n 120 "$work/log.txt"
fi

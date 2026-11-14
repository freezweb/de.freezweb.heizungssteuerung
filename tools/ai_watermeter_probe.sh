#!/bin/sh
set -eu

base="${1:-http://10.1.20.191}"
work="/tmp/ai-watermeter-probe"
mkdir -p "$work"

echo "== dirs =="
for d in \
  /fileserver/ \
  /fileserver/config/ \
  /fileserver/log/ \
  /fileserver/log/message/ \
  /fileserver/log/source/ \
  /fileserver/log/crash/ \
  /fileserver/log/data/
do
  echo "-- $d"
  if curl -m 8 -sS "$base$d" -o "$work/dir.html"; then
    grep -oE 'href="[^"]+' "$work/dir.html" | sed 's/^href="//' | head -n 80 || true
  fi
done

echo "== endpoints =="
for p in \
  /statusflow \
  /sysinfo \
  /cpu_temperature \
  /rssi \
  /date \
  /uptime \
  /info?type=Round \
  /fileserver/config/align.txt \
  /fileserver/config/prevalue.ini \
  /fileserver/config/config.ini \
  /logfile \
  /log \
  /logfile.txt
do
  echo "-- $p"
  if curl -m 8 -sS -D "$work/headers.txt" "$base$p" -o "$work/body.out"; then
    sed -n '1,8p' "$work/headers.txt"
    printf 'bytes='
    wc -c < "$work/body.out"
    head -c 600 "$work/body.out" || true
    printf '\n'
  fi
done

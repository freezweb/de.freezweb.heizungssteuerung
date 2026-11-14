#!/bin/bash
set -euo pipefail
stage=$(mktemp -d /tmp/brunnen-airpurge.XXXXXX)
mkdir -p "$stage/src"
cp -a /opt/heizung/src/heizung "$stage/src/"
cd "$stage"
git apply --ignore-space-change /tmp/brunnen-airpurge.patch
install -m 0644 /tmp/brunnen_entlueftung.py src/heizung/lib/brunnen_entlueftung.py
/opt/heizung/.venv/bin/python -m py_compile src/heizung/__main__.py src/heizung/lib/brunnen_entlueftung.py
PYTHONPATH="$stage/src" /opt/heizung/.venv/bin/python -c 'import heizung.__main__; from heizung.lib.brunnen_entlueftung import BrunnenEntlueftung; print("imports OK")'
printf '%s\n' "$stage"

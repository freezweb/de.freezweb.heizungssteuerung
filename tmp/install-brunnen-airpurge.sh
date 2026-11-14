#!/bin/bash
set -euo pipefail
cd /opt/heizung
test "$(sha256sum src/heizung/__main__.py | cut -d' ' -f1)" = 908cca1fca5150e73a93fc5a276eb6c1ca31f1801b7570aea10b84f1054c3906
backup="/opt/heizung/backups/brunnen-airpurge-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$backup"
cp -a src/heizung/__main__.py "$backup/main.py"
cp -a config/settings.yaml "$backup/settings.yaml"
install -m 0644 /tmp/brunnen-airpurge.asGqRg/src/heizung/__main__.py src/heizung/__main__.py
install -m 0644 /tmp/brunnen-airpurge.asGqRg/src/heizung/lib/brunnen_entlueftung.py src/heizung/lib/brunnen_entlueftung.py
/opt/heizung/.venv/bin/python - <<'PY'
from pathlib import Path
import yaml
p=Path('config/settings.yaml')
raw=p.read_text(encoding='utf-8')
before=yaml.safe_load(raw)
assert 'entlueftung' not in before['brunnen']
assert raw.count('\nbrunnen:\n') == 1
updated=raw.replace('\nbrunnen:\n','\nbrunnen:\n  entlueftung:\n    enabled: true\n    detect_s: 15\n    max_s: 60\n',1)
expected=yaml.safe_load(raw)
expected['brunnen']['entlueftung']={'enabled':True,'detect_s':15,'max_s':60}
assert yaml.safe_load(updated)==expected
p.write_text(updated,encoding='utf-8')
PY
systemctl restart heizung.service
sleep 4
systemctl is-active heizung.service
printf 'Backup: %s\n' "$backup"
journalctl -u heizung.service --since '-8 seconds' --no-pager -n 20

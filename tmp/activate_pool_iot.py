"""Deploy only the verified Pool-Prodino address change on the live RevPi."""
import hashlib
import subprocess
from pathlib import Path

import yaml

live = Path('/opt/heizung/config/settings.yaml')
candidate = Path('/tmp/pool-iot-settings-20260911.yaml')
before_bytes = live.read_bytes()
assert hashlib.sha256(before_bytes).hexdigest() == '417e0c6647c2d9a253e76a6a0901178ec8e84de2c34bb02336de86371d70e975'
before = yaml.safe_load(before_bytes)
after = yaml.safe_load(candidate.read_bytes())
assert before['pool_prodino']['host'] == '10.1.1.146'
assert after['pool_prodino']['host'] == '10.1.20.46'
expected = yaml.safe_load(before_bytes)
expected['pool_prodino']['host'] = '10.1.20.46'
assert expected == after, 'Unexpected settings changes'
backup = Path('/opt/heizung/backups/pool-iot-20260911')
assert not backup.exists(), 'Inspect existing deployment backup before retry'
subprocess.run(['sudo', '-n', 'mkdir', '-m', '700', str(backup)], check=True)
subprocess.run(['sudo', '-n', 'cp', '-p', str(live), str(backup / 'settings.yaml')], check=True)
subprocess.run(['sudo', '-n', 'cp', str(candidate), str(live)], check=True)
assert live.read_bytes() == candidate.read_bytes()
print('Verified sole configuration change: pool_prodino.host -> 10.1.20.46', flush=True)
subprocess.run(['sudo', '-n', 'systemctl', 'restart', 'heizung.service'], check=True)
subprocess.run(['systemctl', 'show', 'heizung.service', '-p', 'ActiveState', '-p', 'MainPID', '-p', 'NRestarts'], check=True)

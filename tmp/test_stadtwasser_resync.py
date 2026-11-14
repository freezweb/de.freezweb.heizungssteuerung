from __future__ import annotations

import importlib.util
import sys
import time


spec = importlib.util.spec_from_file_location(
    "stadtwasser_vision", "/opt/stadtwasser-vision/stadtwasser_vision.py"
)
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)


def reading(value: float) -> object:
    return module.Reading(value, f"{value:.4f}", 0.9, [], [], [])


now = time.time()
state = {
    "validated_m3": 10.0,
    "last_good_epoch": now - 7200,
    "last_value_epoch": now - 7200,
    "last_candidate_m3": 10.0,
    "last_candidate_epoch": now - 7200,
    "recent_candidates": [10.0, 10.0, 10.0],
    "resync_candidates": [],
    "accepted_samples": 0,
    "rejected_samples": 0,
    "consecutive_rejections": 0,
}

for index in range(module.RESYNC_MIN_SAMPLES - 1):
    accepted, _ = module.validate_reading(state, reading(10.300 + index / 10000), now + index)
    assert not accepted

latest = 10.315
accepted, reason = module.validate_reading(state, reading(latest), now + 30)
assert accepted, reason
assert state["validated_m3"] == latest, state
assert state["resync_count"] == 1

blocked_state = dict(state)
blocked_state.update(
    validated_m3=10.0,
    last_good_epoch=now - 7200,
    last_candidate_m3=10.0,
    last_candidate_epoch=now - 7200,
    resync_candidates=[],
)
accepted, reason = module.validate_reading(blocked_state, reading(30.0), now)
assert not accepted
assert "outside safe range" in reason

print("stale re-sync tests: OK")

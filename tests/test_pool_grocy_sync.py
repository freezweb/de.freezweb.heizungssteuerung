import copy
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("pool_grocy_sync", Path(__file__).parents[1] / "tools/pool_grocy_sync.py")
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)
NOW = 1791020000


def row(ident=5000, **changes):
    result = dict(id=ident, product_id=170, transaction_type="consume", amount=-1,
                  undone=0, spoiled=0, stock_id="new-canister-" + str(ident),
                  row_created_timestamp=datetime.fromtimestamp(NOW, timezone.utc).strftime("%Y-%m-%d %H:%M:%S"))
    result.update(changes)
    return result


class MemoryJournal:
    def __init__(self):
        self.data = {"version": 1, "product_id": 170, "baseline_id": 4518, "events": {}, "blocked": False}
        self.saved = []

    def save(self):
        self.saved.append(copy.deepcopy(self.data))


class FakeApi:
    def __init__(self, journal):
        self.journal = journal
        self.logs = [row()]
        self.current = dict(capacity="10000", remaining="5", used="9995", duration="0",
                            pump="off", actual="off", online="on", reset="2026-09-01T00:00:00+00:00")
        self.resets = 0
        self.capacities = 0
        self.messages = []
        self.timeout = False
        self.applied_despite_timeout = False
        self.crash = False

    def rows(self):
        return copy.deepcopy(self.logs)

    def state(self):
        return dict(self.current)

    def capacity(self):
        self.capacities += 1
        self.current["capacity"] = "10000"

    def reset(self):
        assert self.journal.saved[-1]["events"]["5000"]["status"] == "reset_attempted"
        self.resets += 1
        if not self.timeout or self.applied_despite_timeout:
            self.current.update(reset=datetime.fromtimestamp(NOW, timezone.utc).isoformat(), remaining="10000", used="0")
        if self.crash:
            raise SystemExit("Simulated process death after HA accepted reset")
        if self.timeout:
            raise TimeoutError("Ambiguous network result")

    def notify(self, message):
        self.messages.append(message)


class TestPoolGrocySync(unittest.TestCase):
    def setUp(self):
        self.j = MemoryJournal()
        self.api = FakeApi(self.j)
        self.now = NOW
        self.worker = sync.Sync(self.j, self.api, clock=lambda: self.now, sleep=lambda _: None)

    def test_new_withdrawal_and_repeated_poll_reset_once(self):
        self.worker.run()
        self.worker.run()
        self.assertEqual(self.api.resets, 1)
        self.assertEqual(self.j.data["events"]["5000"]["status"], "applied")

    def test_seeded_booking_not_replayed(self):
        self.api.logs = [row(4518, stock_id="x6a90072c6bb51")]
        self.j.data["events"]["4518"] = {"status": "applied", "stock_id": "x6a90072c6bb51"}
        self.worker.run()
        self.assertEqual(self.api.resets, 0)

    def test_purchase_and_stock_edit_do_not_reset(self):
        self.api.logs = [row(transaction_type="purchase", amount=1), row(5001, transaction_type="stock-edit-new", amount=1)]
        self.worker.run()
        self.assertEqual(self.api.resets, 0)

    def test_undone_and_spoiled_withdrawals_ignored(self):
        self.api.logs = [row(undone=1), row(5001, spoiled=1)]
        self.worker.run()
        self.assertEqual(self.api.resets, 0)

    def test_wrong_product_never_applied(self):
        self.api.logs = [row(product_id=110)]
        self.worker.run()
        self.assertEqual(self.api.resets, 0)

    def test_undo_after_apply_blocks_and_notifies_once(self):
        self.worker.run()
        self.api.logs[0]["undone"] = 1
        self.worker.run()
        self.worker.run()
        self.assertTrue(self.j.data["blocked"])
        self.assertEqual(self.api.resets, 1)
        self.assertEqual(len(self.api.messages), 1)

    def test_pump_activity_defers_then_applies(self):
        self.api.current["actual"] = "on"
        self.worker.run()
        self.assertEqual(self.api.resets, 0)
        self.api.current["actual"] = "off"
        self.worker.run()
        self.assertEqual(self.api.resets, 1)

    def test_undo_while_deferred_cancels(self):
        self.api.current["actual"] = "on"
        self.worker.run()
        self.api.logs[0]["undone"] = 1
        self.api.current["actual"] = "off"
        self.worker.run()
        self.assertEqual(self.api.resets, 0)
        self.assertEqual(self.j.data["events"]["5000"]["status"], "cancelled")

    def test_unavailable_and_invalid_states_never_reset(self):
        for field, value in [("online", "off"), ("remaining", "nan"), ("used", "unknown"), ("reset", "unavailable")]:
            with self.subTest(field=field):
                original = self.api.current[field]
                self.api.current[field] = value
                self.worker.run()
                self.assertEqual(self.api.resets, 0)
                self.api.current[field] = original

    def test_capacity_adjustment_is_inventory_only(self):
        self.api.current["capacity"] = "5000"
        self.worker.run()
        self.assertEqual(self.api.capacities, 1)
        self.assertEqual(self.api.resets, 1)

    def test_ambiguous_timeout_never_repeats_reset(self):
        self.api.timeout = True
        self.worker.run()
        self.worker.run()
        self.now += 121
        self.worker.run()
        self.assertEqual(self.api.resets, 1)
        self.assertTrue(self.j.data["blocked"])

    def test_timeout_with_success_reconciles_without_repeat(self):
        self.api.timeout = self.api.applied_despite_timeout = True
        self.worker.run()
        self.worker.run()
        self.assertEqual(self.api.resets, 1)
        self.assertEqual(self.j.data["events"]["5000"]["status"], "applied")

    def test_crash_after_reset_recovers_without_repeat(self):
        self.api.crash = True
        with self.assertRaises(SystemExit):
            self.worker.run()
        restarted = sync.Sync(self.j, self.api, clock=lambda: NOW, sleep=lambda _: None)
        restarted.run()
        self.assertEqual(self.api.resets, 1)
        self.assertEqual(self.j.data["events"]["5000"]["status"], "applied")

    def test_following_dose_still_confirms_inventory_balance(self):
        self.api.timeout = self.api.applied_despite_timeout = True
        self.worker.run()
        self.api.current.update(remaining="9990", used="10", pump="on", actual="on")
        self.worker.run()
        self.assertEqual(self.j.data["events"]["5000"]["status"], "applied")

    def test_multiple_canisters_require_review(self):
        self.api.logs.append(row(5001))
        self.worker.run()
        self.assertTrue(self.j.data["blocked"])
        self.assertEqual(self.api.resets, 0)

    def test_same_stock_identity_different_log_does_not_reset_twice(self):
        self.worker.run()
        self.api.logs.append(row(5001, stock_id=self.api.logs[0]["stock_id"]))
        self.worker.run()
        self.assertEqual(self.api.resets, 1)
        self.assertTrue(self.j.data["blocked"])

    def test_late_backlog_is_not_blindly_applied(self):
        self.now += 86401
        self.worker.run()
        self.assertEqual(self.api.resets, 0)
        self.assertTrue(self.j.data["blocked"])

    def test_multiple_units_require_review(self):
        self.api.logs[0]["amount"] = -2
        self.worker.run()
        self.assertTrue(self.j.data["blocked"])
        self.assertEqual(self.api.resets, 0)

    def test_missing_journal_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(FileNotFoundError):
                sync.Journal(Path(directory) / "state.json")

    def test_reads_scanner_constants_without_importing_process(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "scanner.py"
            path.write_text("GROCY_URL = 'http://example.invalid'\nAPI_KEY = 'test-key'\nraise RuntimeError('Never execute scanner')\n")
            api = sync.Api(dict(scanner_source=str(path), ha_url="http://ha.invalid", ha_token="test-token"))
            self.assertEqual(api.grocy_url, "http://example.invalid")
            self.assertEqual(api.grocy.headers["GROCY-API-KEY"], "test-key")


if __name__ == "__main__":
    unittest.main()

import importlib.util
import pathlib
import unittest
from datetime import date
from unittest import mock


MODULE_PATH = pathlib.Path(__file__).with_name("grocy_medication.py")
SPEC = importlib.util.spec_from_file_location("grocy_medication_live", str(MODULE_PATH))
medication = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(medication)


class Response:
    def __init__(self, status_code, data=None, text=""):
        self.status_code = status_code
        self._data = data
        self.text = text

    def json(self):
        return self._data


class MedicationBookingTest(unittest.TestCase):
    def test_finds_purchase_by_scan_id(self):
        rows = [
            {
                "product_id": 42,
                "transaction_type": "purchase",
                "undone": 0,
                "amount": 1,
                "note": "Arzneimittelpackung; Scan-ID package:1",
            }
        ]
        with mock.patch.object(
            medication.requests, "get", return_value=Response(200, rows)
        ):
            self.assertTrue(
                medication._grocy_has_blister_booking(
                    "http://grocy", "secret", 42, "package:1"
                )
            )

    def test_http_400_after_stock_side_effect_is_committed(self):
        session = {
            "current": {
                "blister_count": 0,
                "package_fingerprint": "package",
                "product_id": 42,
                "mapping": {},
                "total_units_per_pack": 10,
                "auto_finish_after_first": False,
            }
        }
        code = {
            "expiry": date(2029, 1, 31),
            "batch": "BATCH",
            "serial": "SERIAL",
        }
        with mock.patch.object(
            medication, "_reserve_blister", return_value="package:1"
        ), mock.patch.object(
            medication.requests,
            "post",
            return_value=Response(400, text="Label response failed"),
        ), mock.patch.object(
            medication, "_grocy_has_blister_booking", return_value=True
        ), mock.patch.object(
            medication, "_commit_blister"
        ) as commit, mock.patch.object(
            medication, "_save_session"
        ) as save, mock.patch.object(
            medication, "_release_blister"
        ) as release:
            result = medication._book_one_blister(
                code, session, "http://grocy", "secret"
            )

        self.assertEqual("blister_booked", result["status"])
        self.assertEqual(1, session["current"]["blister_count"])
        commit.assert_called_once_with("package:1")
        save.assert_called_once_with(session)
        release.assert_not_called()


if __name__ == "__main__":
    unittest.main()

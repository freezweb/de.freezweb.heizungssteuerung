#!/usr/bin/env python3
"""Transfer new, confirmed Grocy 10 L canister consumptions to HA inventory.

This service never consumes stock in Grocy and never commands a pump. The
atomic JSON journal is an at-most-once command ledger, not a stock database.
"""
import argparse
import ast
from datetime import datetime, timezone
try:
    import fcntl
except ImportError:  # Pure reconciliation tests also run on the Windows workstation.
    fcntl = None
import json
import logging
import math
import os
from pathlib import Path
import tempfile
import time

import requests

LOG = logging.getLogger("pool-grocy-sync")
PRODUCT_ID = 170
VOLUME_ML = 10000
PREFIX = "heizung_hauptsteuerung_pool_flockung_"
ENTITIES = {
    "capacity": "number." + PREFIX + "kanister_groesse",
    "remaining": "sensor." + PREFIX + "kanister_rest_ml",
    "used": "sensor." + PREFIX + "kanister_verbrauch",
    "reset": "sensor." + PREFIX + "kanister_letzter_reset",
    "pump": "binary_sensor." + PREFIX + "pumpe",
    "actual": "binary_sensor." + PREFIX + "pumpe_ist",
    "duration": "sensor." + PREFIX + "restzeit",
    "online": "binary_sensor.heizung_hauptsteuerung_prodino_pool_online",
}


def epoch(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


def valid_consumption(row):
    try:
        return (int(row["product_id"]) == PRODUCT_ID
                and row["transaction_type"] == "consume"
                and float(row["amount"]) == -1
                and int(row.get("undone") or 0) == 0
                and int(row.get("spoiled") or 0) == 0
                and bool(row.get("stock_id")))
    except (KeyError, ValueError, TypeError):
        return False


def ready(state):
    try:
        values = [float(state[k]) for k in ("capacity", "remaining", "used", "duration")]
        return (all(math.isfinite(v) and v >= 0 for v in values)
                and state["online"] == "on"
                and state["pump"] == state["actual"] == "off"
                and float(state["duration"]) == 0
                and epoch(state["reset"]) > 0)
    except (KeyError, ValueError, TypeError):
        return False


def confirmed(item, state):
    try:
        reset = epoch(state["reset"])
        return (state["online"] == "on"
                and reset > epoch(item["before"]["reset"])
                and item["attempt_at"] - 2 <= reset <= item["attempt_at"] + 120
                and float(state["capacity"]) == VOLUME_ML
                and 0 <= float(state["remaining"]) <= VOLUME_ML
                and float(state["used"]) >= 0
                and abs(float(state["remaining"]) + float(state["used"]) - VOLUME_ML) <= 0.1)
    except (KeyError, ValueError, TypeError):
        return False


class Journal:
    def __init__(self, path):
        self.path = Path(path)
        # Missing state must not replay every historic consumption.
        self.data = json.loads(self.path.read_text())
        if self.data.get("version") != 1 or self.data.get("product_id") != PRODUCT_ID:
            raise ValueError("Invalid journal; explicit bootstrap required")

    def save(self):
        fd, name = tempfile.mkstemp(prefix=".pool-sync-", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w") as handle:
                json.dump(self.data, handle, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(name, self.path)
            directory = os.open(self.path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            if os.path.exists(name):
                os.unlink(name)


class Api:
    def __init__(self, config):
        self.config = config
        # Reuse the scanner's existing Grocy credential without importing its
        # serial-port process or copying its credential into another file.
        tree = ast.parse(Path(config["scanner_source"]).read_text())
        constants = {}
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id in ("API_KEY", "GROCY_URL"):
                        value = ast.literal_eval(node.value)
                        if not isinstance(value, str) or not value:
                            raise ValueError("Invalid scanner credential configuration")
                        constants[target.id] = value
        self.grocy_url = constants["GROCY_URL"].rstrip("/")
        self.grocy = requests.Session()
        self.grocy.headers["GROCY-API-KEY"] = constants["API_KEY"]
        self.ha = requests.Session()
        self.ha.headers["Authorization"] = "Bearer " + config["ha_token"]
        self.ha_url = config["ha_url"].rstrip("/")

    def rows(self):
        response = self.grocy.get(self.grocy_url + "/api/objects/stock_log",
                                  params={"query[]": "product_id=170", "order": "id:asc"}, timeout=15)
        response.raise_for_status()
        rows = response.json()
        if not isinstance(rows, list) or any(int(r["product_id"]) != PRODUCT_ID for r in rows):
            raise ValueError("Unexpected Grocy stock log response")
        return rows

    def state(self):
        response = self.ha.get(self.ha_url + "/api/states", timeout=15)
        response.raise_for_status()
        states = {x["entity_id"]: x["state"] for x in response.json()}
        return {key: states.get(entity, "unavailable") for key, entity in ENTITIES.items()}

    def service(self, domain, service, payload):
        response = self.ha.post(self.ha_url + "/api/services/" + domain + "/" + service,
                                json=payload, timeout=15)
        response.raise_for_status()

    def capacity(self):
        self.service("number", "set_value", {"entity_id": ENTITIES["capacity"], "value": VOLUME_ML})

    def reset(self):
        self.service("button", "press", {"entity_id": "button." + PREFIX + "kanister_reset"})

    def notify(self, message):
        self.service("telegram_bot", "send_message", {
            "chat_id": [-4649956506], "parse_mode": "plain_text", "message": message})


class Sync:
    def __init__(self, journal, api, clock=time.time, sleep=time.sleep):
        self.journal, self.api, self.clock, self.sleep = journal, api, clock, sleep
        self.data = journal.data

    def review(self, item, reason):
        item.update(status="review", reason=reason)
        self.data["blocked"] = True
        self.journal.save()

    def notifications(self):
        for ident, item in self.data["events"].items():
            if (item["status"] == "queued" and self.clock() - item["seen_at"] > 900
                    and not item.get("waiting_notice_attempted")):
                item["waiting_notice_attempted"] = self.clock()
                self.journal.save()
                try:
                    self.api.notify("Pool-Kanister: Die Uebernahme von Grocy-Buchung %s wartet seit "
                                    "ueber 15 Minuten auf eine erreichbare, ruhende Dosierpumpe. "
                                    "Der Bestand wurde noch nicht zurueckgesetzt." % ident)
                except Exception:
                    LOG.error("Waiting notification uncertain for Grocy log %s", ident)
                self.journal.save()
            if item["status"] != "review" or item.get("notice_attempted"):
                continue
            # Do not blindly resend on an uncertain Telegram response.
            item["notice_attempted"] = self.clock()
            self.journal.save()
            try:
                self.api.notify("Pool-Kanister: Grocy-Buchung %s muss geprueft werden (%s). "
                                "Weitere Bestandsuebernahmen sind pausiert; die Heizung und Dosierung "
                                "laufen unveraendert weiter." % (ident, item["reason"]))
                item["notice_accepted"] = True
            except Exception:
                LOG.error("Review notification uncertain for Grocy log %s", ident)
            self.journal.save()

    def run(self):
        rows = self.api.rows()
        by_id = {str(r["id"]): r for r in rows}
        events = self.data["events"]
        for ident, item in events.items():
            if item["status"] not in ("applied", "queued", "reset_attempted"):
                continue
            row = by_id.get(ident)
            if not row or not valid_consumption(row) or row.get("stock_id") != item["stock_id"]:
                if item["status"] == "queued":
                    item["status"] = "cancelled"
                else:
                    self.review(item, "Buchung nach Uebernahme storniert oder veraendert")
        for ident, row in by_id.items():
            if int(ident) <= self.data["baseline_id"] or ident in events:
                continue
            if row.get("transaction_type") != "consume":
                continue
            events[ident] = {"stock_id": row.get("stock_id"), "source": row,
                             "status": "queued" if valid_consumption(row) else "ignored",
                             "seen_at": self.clock()}
            if valid_consumption(row) and any(
                    other != ident and event.get("stock_id") == row.get("stock_id")
                    and event["status"] in ("applied", "reset_attempted")
                    for other, event in events.items()):
                self.review(events[ident], "Dieser einzelne Kanister wurde bereits uebernommen")
            if not valid_consumption(row) and not int(row.get("undone") or 0) and not int(row.get("spoiled") or 0):
                self.review(events[ident], "Keine eindeutige Ausbuchung eines einzelnen 10-Liter-Kanisters")
        self.journal.save()
        pending = [x for x in events.values() if x["status"] in ("queued", "reset_attempted")]
        if len(pending) > 1:
            for item in pending:
                self.review(item, "Mehrere neue Kanister: Zuordnung zum angeschlossenen Kanister unklar")
        if self.data.get("blocked"):
            self.notifications()
            return
        for item in pending:
            self.process(item)
        self.data["last_successful_poll"] = self.clock()
        self.journal.save()
        self.notifications()

    def process(self, item):
        state = self.api.state()
        if item["status"] == "reset_attempted":
            if confirmed(item, state):
                item.update(status="applied", after=state, applied_at=self.clock())
                self.journal.save()
            elif self.clock() - item["attempt_at"] > 120:
                self.review(item, "Bestaetigung des Kanisterresets unklar; keine automatische Wiederholung")
            return
        if item["status"] != "queued":
            return
        created = item["source"].get("row_created_timestamp", "")
        try:
            age = self.clock() - datetime.fromisoformat(created).replace(tzinfo=timezone.utc).timestamp()
        except (ValueError, TypeError):
            age = float("inf")
        if age > 86400 or age < -7200:
            self.review(item, "Verspaetete oder unklare Buchungszeit; Bestandsreset nicht sicher")
            return
        if not ready(state):
            return
        if float(state["capacity"]) != VOLUME_ML:
            self.api.capacity()
            self.sleep(2)
            state = self.api.state()
            if not ready(state) or float(state["capacity"]) != VOLUME_ML:
                return
        row = next((r for r in self.api.rows() if r["id"] == item["source"]["id"]), None)
        if not row or not valid_consumption(row) or row.get("stock_id") != item["stock_id"]:
            item["status"] = "cancelled"
            self.journal.save()
            return
        item.update(status="reset_attempted", attempt_at=self.clock(), before=state)
        self.journal.save()
        # Persist BEFORE the only non-idempotent action. A crash or timeout
        # after this point can only reconcile or request review, never resend.
        try:
            self.api.reset()
        except Exception:
            LOG.warning("Reset result uncertain for Grocy log %s", item["source"]["id"])
            return
        for _ in range(15):
            self.sleep(1)
            state = self.api.state()
            if confirmed(item, state):
                item.update(status="applied", after=state, applied_at=self.clock())
                self.journal.save()
                LOG.info("Grocy log %s: 10 L canister confirmed in HA", item["source"]["id"])
                return


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="/etc/pool-grocy-sync.json")
    parser.add_argument("--state", default="/var/lib/pool-grocy-sync/state.json")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    config = json.loads(Path(args.config).read_text())
    if fcntl is None:
        raise RuntimeError("The live service requires a POSIX file lock")
    with open(args.state + ".lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        journal = Journal(args.state)
        api = Api(config)
        try:
            Sync(journal, api).run()
            journal.data.pop("failure_since", None)
            journal.data.pop("failure_notice_attempted", None)
            journal.save()
        except Exception as exc:
            now = time.time()
            journal.data.setdefault("failure_since", now)
            journal.data["last_error_type"] = type(exc).__name__
            if now - journal.data["failure_since"] > 900 and not journal.data.get("failure_notice_attempted"):
                journal.data["failure_notice_attempted"] = now
                journal.save()
                try:
                    api.notify("Pool-Kanister: Automatische Grocy-Uebernahme seit ueber 15 Minuten "
                               "gestoert. Bestehende Heizung und Dosierung laufen unabhaengig weiter.")
                except Exception:
                    LOG.error("Failure notification could not be confirmed")
            journal.save()
            raise


if __name__ == "__main__":
    main()

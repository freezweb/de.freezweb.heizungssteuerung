#!/usr/bin/env python3
import argparse
import calendar
import hashlib
import html
import json
import logging
import os
import re
import sqlite3
import uuid
from datetime import date, datetime

import requests

GS = "\x1d"
RS = "\x1e"
EOT = "\x04"
# Kept only so an old control slip cannot accidentally be treated as a product.
CONTROL_START = "MED-ANLEGEN"
CONTROL_DONE = "MED-FERTIG"
SELECTION_PREFIX = "MED-AUSWAHL-"
MAPPING_FILE = os.environ.get("MEDICATION_MAPPING_FILE", "/etc/grocy-medications.json")
STATE_DIR = os.environ.get("GROCY_SCANNER_STATE_DIR", "/var/lib/grocy-scanner")
DB_FILE = os.path.join(STATE_DIR, "medication-scans.sqlite3")
PENDING_FILE = os.path.join(STATE_DIR, "pending-medications.json")
SELECTION_FILE = os.path.join(STATE_DIR, "medication-selection.json")
SESSION_FILE = os.path.join(STATE_DIR, "medication-session.json")
INVALID_SCAN_FILE = os.path.join(STATE_DIR, "last-invalid-medication-scan.json")
NO_EXPIRY_DATE = date(2999, 12, 31)
MEDICATION_PRODUCT_GROUP_ID = int(os.environ.get("MEDICATION_PRODUCT_GROUP_ID", "14"))
MEDICATION_LOCATION_ID = int(os.environ.get("MEDICATION_LOCATION_ID", "4"))
MEDICATION_QU_ID = int(os.environ.get("MEDICATION_QU_ID", "2"))
RESEARCH_URL = os.environ.get(
    "MEDICATION_RESEARCH_URL",
    "https://www.shop-apotheke.com/arzneimittel/{pzn}/",
)
logger = logging.getLogger(__name__)


class MedicationParseError(ValueError):
    pass


class MedicationResearchError(RuntimeError):
    def __init__(self, message, candidates=None):
        super().__init__(message)
        self.candidates = candidates or []


def _expiry(value):
    if not re.match(r"^\d{6}$", value or ""):
        raise MedicationParseError("Verfallsdatum hat nicht das Format YYMMDD")
    year = 2000 + int(value[:2])
    month = int(value[2:4])
    day = int(value[4:6])
    if month < 1 or month > 12:
        raise MedicationParseError("Ungueltiger Monat")
    if day == 0:
        day = calendar.monthrange(year, month)[1]
    try:
        return date(year, month, day)
    except ValueError:
        raise MedicationParseError("Ungueltiges Verfallsdatum")


def _require(fields, names):
    missing = [name for name in names if not fields.get(name)]
    if missing:
        raise MedicationParseError("Pflichtfelder fehlen: " + ", ".join(missing))


def _parenthesized(raw):
    matches = list(re.finditer(r"\((01|10|17|21|240|241|242|710|9[0-9])\)", raw))
    if not matches or matches[0].start() != 0:
        raise MedicationParseError("Ungueltige GS1-Darstellung")
    fields = {}
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(raw)
        ai = match.group(1)
        if ai in fields:
            raise MedicationParseError("Doppelte GS1-Kennung " + ai)
        fields[ai] = raw[start:end].strip()
    return fields


def _parse_gs1(raw):
    if raw.startswith("]d2"):
        raw = raw[3:]
    if raw.startswith("("):
        fields = _parenthesized(raw)
    else:
        fields = {}
        position = 0
        fixed = {"01": 14, "11": 6, "15": 6, "17": 6}
        while position < len(raw):
            if raw[position] == GS:
                position += 1
                continue
            if raw.startswith("710", position):
                ai = "710"
                position += 3
            else:
                ai = raw[position:position + 2]
                position += 2
            if ai in fixed:
                length = fixed[ai]
                value = raw[position:position + length]
                if len(value) != length or not value.isdigit():
                    raise MedicationParseError("Ungueltiger Wert fuer GS1 AI " + ai)
                position += length
            elif ai in ("10", "21", "240", "241", "242", "710") or re.match(r"^9[0-9]$", ai):
                separator = raw.find(GS, position)
                if separator == -1:
                    value = raw[position:]
                    position = len(raw)
                else:
                    value = raw[position:separator]
                    position = separator + 1
            else:
                raise MedicationParseError("Nicht unterstuetzte oder unklare GS1-Kennung")
            if ai in fields:
                raise MedicationParseError("Doppelte GS1-Kennung " + ai)
            fields[ai] = value
    _require(fields, ("01", "17", "10", "21"))
    if not re.match(r"^\d{14}$", fields["01"]):
        raise MedicationParseError("GTIN/NTIN muss 14-stellig sein")
    pzn = fields.get("710")
    if not pzn and fields["01"].startswith("04150"):
        pzn = fields["01"][5:13]
    return {
        "scheme": "GS1",
        "code_type": "GTIN_OR_NTIN",
        "product_code": fields["01"],
        "expiry": _expiry(fields["17"]),
        "batch": fields["10"],
        "serial": fields["21"],
        "pzn": pzn,
    }


def _parse_ifa(raw):
    header = "[)>" + RS + "06" + GS
    if raw.startswith(header):
        raw = raw[len(header):]
    elif raw.startswith("[)>06" + GS):
        raw = raw[len("[)>06" + GS):]
    if raw.endswith(RS + EOT):
        raw = raw[:-2]
    fields = {}
    for part in raw.split(GS):
        if not part:
            continue
        matched = False
        for prefix in ("9N", "8P", "1T", "D", "S"):
            if part.startswith(prefix):
                if prefix in fields:
                    raise MedicationParseError("Doppelte IFA-Kennung " + prefix)
                fields[prefix] = part[len(prefix):]
                matched = True
                break
        if not matched:
            raise MedicationParseError("Nicht unterstuetztes IFA-Feld")
    product_key = "9N" if fields.get("9N") else ("8P" if fields.get("8P") else None)
    if not product_key:
        raise MedicationParseError("PPN oder NTIN fehlt")
    _require(fields, ("1T", "D", "S"))
    product_code = fields[product_key]
    pzn = None
    if product_key == "9N" and re.match(r"^11\d{10}$", product_code):
        pzn = product_code[2:10]
    elif product_key == "8P" and re.match(r"^0?4150\d{9}$", product_code):
        normalized = product_code.zfill(14)
        pzn = normalized[5:13]
    return {
        "scheme": "IFA-PPN",
        "code_type": "PPN" if product_key == "9N" else "NTIN",
        "product_code": product_code,
        "expiry": _expiry(fields["D"]),
        "batch": fields["1T"],
        "serial": fields["S"],
        "pzn": pzn,
    }


def _ean13_is_valid(value):
    if not re.match(r"^\d{13}$", value or ""):
        return False
    weighted = sum(int(digit) * (1 if index % 2 == 0 else 3)
                   for index, digit in enumerate(value[:12]))
    return (10 - weighted % 10) % 10 == int(value[-1])


def _pzn_is_valid(value):
    if not re.match(r"^\d{8}$", value or ""):
        return False
    check = sum((index + 1) * int(digit) for index, digit in enumerate(value[:7])) % 11
    return check != 10 and check == int(value[-1])


def _pzn_ean(pzn):
    body = "4150" + pzn
    weighted = sum(int(digit) * (1 if index % 2 == 0 else 3)
                   for index, digit in enumerate(body))
    return body + str((10 - weighted % 10) % 10)


def _parse_pzn_barcode(raw):
    normalized = raw.strip().upper()
    match = re.match(r"^PZN[- :]*([0-9]{7,8})$", normalized)
    if match:
        pzn = match.group(1).zfill(8)
    elif re.match(r"^-?[0-9]{7,8}$", normalized):
        pzn = normalized.lstrip("-").zfill(8)
    elif re.match(r"^4150[0-9]{9}$", normalized) and _ean13_is_valid(normalized):
        pzn = normalized[4:12]
    else:
        raise MedicationParseError("Unbekanntes PZN-Barcodeformat")
    if not _pzn_is_valid(pzn):
        raise MedicationParseError("Ungueltige PZN-Pruefziffer")
    return {
        "scheme": "PZN-BARCODE",
        "code_type": "PZN",
        "product_code": pzn,
        "expiry": None,
        "batch": None,
        "serial": None,
        "pzn": pzn,
    }


def _is_pzn_barcode(raw):
    try:
        _parse_pzn_barcode(raw)
        return True
    except MedicationParseError:
        return False


def looks_like_medication(raw):
    return (
        _is_pzn_barcode(raw)
        or raw.startswith("]d2")
        or raw.startswith("[)>")
        or raw.startswith("9N")
        or raw.startswith("8P")
        or raw.startswith("(")
        or (len(raw) > 30 and raw.startswith("01"))
    )


def is_control_code(raw):
    return raw in (CONTROL_START, CONTROL_DONE)


def parse_medication(raw):
    raw = raw.rstrip("\r\n")
    if _is_pzn_barcode(raw):
        return _parse_pzn_barcode(raw)
    if raw.startswith("]d2") or raw.startswith("(") or raw.startswith("01"):
        return _parse_gs1(raw)
    if raw.startswith("[)>") or raw.startswith("9N") or raw.startswith("8P"):
        return _parse_ifa(raw)
    raise MedicationParseError("Unbekanntes DataMatrix-Format")


def _key(code):
    return code["code_type"] + ":" + code["product_code"]


def _mapping_keys(code):
    keys = []
    if code.get("pzn"):
        keys.append("PZN:" + code["pzn"])
    keys.append(_key(code))
    for barcode in _barcode_lookup_values(code):
        keys.append("BARCODE:" + barcode)
    return keys


def _unique(values):
    result = []
    seen = set()
    for value in values:
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _barcode_lookup_values(code):
    product_code = str(code.get("product_code") or "")
    values = [product_code]
    if code.get("pzn") and _pzn_is_valid(str(code["pzn"])):
        values.append(_pzn_ean(str(code["pzn"])))
    if re.match(r"^\d{14}$", product_code) and product_code.startswith("0"):
        values.append(product_code[1:])
    if re.match(r"^\d{13}$", product_code):
        values.append("0" + product_code)
    return _unique(values)


def _package_fingerprint(code):
    if not code.get("serial"):
        source = "|".join((code["code_type"], code["product_code"], uuid.uuid4().hex))
    else:
        source = "|".join((code["code_type"], code["product_code"], code["serial"]))
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def _scan_identity(code):
    if code.get("serial"):
        return "SERIAL:" + _package_fingerprint(code)
    return "PZN:" + code["pzn"]


def _supports_package_dedupe(code):
    return bool(code.get("serial"))


def _write_invalid_scan(raw, digest, message):
    payload = {
        "timestamp": datetime.now().isoformat(),
        "digest": digest,
        "message": str(message),
        "raw_repr": repr(raw),
        "raw_hex": raw.encode("utf-8", errors="surrogateescape").hex(),
    }
    try:
        _atomic_json(INVALID_SCAN_FILE, payload)
    except Exception:
        logger.exception("Ungueltiger Scan konnte nicht fuer Diagnose gespeichert werden")


def _expiry_for_grocy(code):
    return code.get("expiry") or NO_EXPIRY_DATE


def _expiry_label(code):
    return code["expiry"].isoformat() if code.get("expiry") else "nicht vorhanden"


def _batch_label(code):
    return code.get("batch") or "nicht vorhanden"


def _ensure_state():
    if not os.path.isdir(STATE_DIR):
        os.makedirs(STATE_DIR, 0o700)
    os.chmod(STATE_DIR, 0o700)
    with sqlite3.connect(DB_FILE) as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS medication_blisters ("
            "idempotency_key TEXT PRIMARY KEY, package_fingerprint TEXT NOT NULL, "
            "sequence INTEGER NOT NULL, status TEXT NOT NULL, product_id INTEGER NOT NULL, "
            "expiry TEXT NOT NULL, batch TEXT NOT NULL, created_at TEXT NOT NULL, "
            "committed_at TEXT)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS completed_medication_packages ("
            "package_fingerprint TEXT PRIMARY KEY, product_id INTEGER NOT NULL, "
            "blister_count INTEGER NOT NULL, total_units REAL NOT NULL, "
            "completed_at TEXT NOT NULL)"
        )


def _load_mappings():
    if not os.path.exists(MAPPING_FILE):
        return {"mappings": {}}
    with open(MAPPING_FILE, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data.get("mappings"), dict):
        raise ValueError("mappings fehlt in " + MAPPING_FILE)
    return data


def _atomic_json(path, data, mode=0o600):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def _load_session():
    if not os.path.exists(SESSION_FILE):
        return None
    with open(SESSION_FILE, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _save_session(session):
    _ensure_state()
    _atomic_json(SESSION_FILE, session)


def _clear_session():
    if os.path.exists(SESSION_FILE):
        os.unlink(SESSION_FILE)


def _save_pending(code):
    _ensure_state()
    data = {"pending": {}}
    if os.path.exists(PENDING_FILE):
        try:
            with open(PENDING_FILE, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except Exception:
            logger.exception("Pending-Datei konnte nicht gelesen werden")
    if not isinstance(data.get("pending"), dict):
        data = {"pending": {}}
    pending_key = _mapping_keys(code)[0]
    data["pending"][pending_key] = {
        "scheme": code["scheme"],
        "code_type": code["code_type"],
        "product_code": code["product_code"],
        "pzn": code.get("pzn"),
        "expiry": _expiry_label(code),
        "batch": _batch_label(code),
        "serial_hash": _package_fingerprint(code) if code.get("serial") else None,
        "last_seen": datetime.now().isoformat(),
    }
    _atomic_json(PENDING_FILE, data)


def _selection_code(pzn, index):
    return SELECTION_PREFIX + str(pzn) + "-" + str(index).zfill(2)


def _load_selection_requests():
    if not os.path.exists(SELECTION_FILE):
        return {"requests": {}}
    try:
        with open(SELECTION_FILE, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except Exception:
        logger.exception("Auswahldatei konnte nicht gelesen werden")
        return {"requests": {}}
    if not isinstance(data.get("requests"), dict):
        return {"requests": {}}
    return data


def _save_selection_request(raw, code, candidates):
    _ensure_state()
    pzn = code.get("pzn")
    if not pzn:
        return []
    serializable = []
    for index, candidate in enumerate(candidates[:20], start=1):
        item = dict(candidate)
        item["selection_code"] = _selection_code(pzn, index)
        serializable.append(item)
    data = _load_selection_requests()
    data["requests"][pzn] = {
        "pzn": pzn,
        "mapping_key": _mapping_keys(code)[0],
        "raw": raw,
        "expiry": _expiry_label(code),
        "batch": _batch_label(code),
        "last_seen": datetime.now().isoformat(),
        "candidates": serializable,
    }
    _atomic_json(SELECTION_FILE, data)
    return serializable


def _find_selection(raw):
    value = raw.strip()
    if not value.startswith(SELECTION_PREFIX):
        return None, None
    data = _load_selection_requests()
    for request in data.get("requests", {}).values():
        for candidate in request.get("candidates", []):
            if candidate.get("selection_code") == value:
                return request, candidate
    return None, None


def _clear_selection(pzn):
    data = _load_selection_requests()
    if data.get("requests", {}).pop(pzn, None) is not None:
        _atomic_json(SELECTION_FILE, data)


def _completed(package_fingerprint):
    _ensure_state()
    with sqlite3.connect(DB_FILE) as db:
        return db.execute(
            "SELECT blister_count FROM completed_medication_packages "
            "WHERE package_fingerprint=?",
            (package_fingerprint,),
        ).fetchone()


def _completed_package(package_fingerprint):
    _ensure_state()
    with sqlite3.connect(DB_FILE) as db:
        row = db.execute(
            "SELECT package_fingerprint, product_id, blister_count, total_units, completed_at "
            "FROM completed_medication_packages WHERE package_fingerprint=?",
            (package_fingerprint,),
        ).fetchone()
    if not row:
        return None
    return {
        "package_fingerprint": row[0],
        "product_id": int(row[1]),
        "blister_count": int(row[2]),
        "total_units": float(row[3]),
        "completed_at": row[4],
    }


def _raw_barcode_aliases(raw, code):
    values = []
    if raw:
        values.append(str(raw).strip())
    values.extend(_barcode_lookup_values(code))
    if code.get("serial"):
        values.append("MEDSER:" + _package_fingerprint(code))
    return _unique(values)


def _ensure_product_barcode_aliases(raw, code, product_id, grocy_url, api_key):
    try:
        existing_rows = _grocy_get(grocy_url, api_key, "/api/objects/product_barcodes")
    except Exception:
        logger.exception("Grocy-Barcodeliste konnte nicht gelesen werden")
        return
    existing = {str(row.get("barcode")): int(row.get("product_id") or 0) for row in existing_rows}
    for barcode in _raw_barcode_aliases(raw, code):
        linked_product = existing.get(str(barcode))
        if linked_product == int(product_id):
            continue
        if linked_product and linked_product != int(product_id):
            logger.warning(
                "Barcode %s ist bereits Produkt %s zugeordnet, erwartet %s",
                barcode,
                linked_product,
                product_id,
            )
            continue
        try:
            _grocy_create(
                grocy_url,
                api_key,
                "product_barcodes",
                {
                    "product_id": int(product_id),
                    "barcode": str(barcode),
                    "qu_id": MEDICATION_QU_ID,
                    "amount": 1,
                },
            )
            existing[str(barcode)] = int(product_id)
            logger.info("Grocy-Barcodealias fuer Medikamentenprodukt %s angelegt", product_id)
        except Exception:
            logger.exception("Grocy-Barcodealias konnte nicht angelegt werden")


def _grocy_product_name(grocy_url, api_key, product_id):
    try:
        product = _grocy_get(grocy_url, api_key, "/api/objects/products/" + str(product_id))
        return product.get("name") or ("Produkt " + str(product_id))
    except Exception:
        logger.exception("Produktname konnte nicht gelesen werden")
        return "Produkt " + str(product_id)


def _stock_amount(grocy_url, api_key, product_id):
    headers = {"GROCY-API-KEY": api_key}
    response = requests.get(
        grocy_url.rstrip("/") + "/api/stock/products/" + str(product_id),
        headers=headers,
        timeout=10,
    )
    if response.status_code != 200:
        return None
    try:
        return float(response.json().get("stock_amount"))
    except Exception:
        return None


def _consume_medication_product(product_id, grocy_url, api_key):
    headers = {"GROCY-API-KEY": api_key, "Content-Type": "application/json"}
    product_name = _grocy_product_name(grocy_url, api_key, product_id)
    response = requests.post(
        grocy_url.rstrip("/") + "/api/stock/products/" + str(product_id) + "/consume",
        json={"amount": 1, "spoiled": False, "transaction_type": "consume"},
        headers=headers,
        timeout=30,
    )
    if response.status_code != 200:
        logger.error(
            "Medikament konnte nicht ausgebucht werden, HTTP %s: %s",
            response.status_code,
            response.text,
        )
        return {
            "handled": True,
            "status": "consume_error",
            "http_status": response.status_code,
            "product_id": int(product_id),
            "product_name": product_name,
        }
    remaining = _stock_amount(grocy_url, api_key, product_id)
    logger.info("Medikamentenprodukt %s ausgebucht", product_id)
    return {
        "handled": True,
        "status": "consumed",
        "product_id": int(product_id),
        "product_name": product_name,
        "remaining_stock": remaining,
    }


def _reserve_blister(package_fingerprint, sequence, product_id, code):
    _ensure_state()
    key = package_fingerprint + ":" + str(sequence)
    with sqlite3.connect(DB_FILE) as db:
        if db.execute(
            "SELECT status FROM medication_blisters WHERE idempotency_key=?", (key,)
        ).fetchone():
            return None
        db.execute(
            "INSERT INTO medication_blisters "
            "(idempotency_key,package_fingerprint,sequence,status,product_id,"
            "expiry,batch,created_at) VALUES (?,?,?,'pending',?,?,?,?)",
            (
                key,
                package_fingerprint,
                sequence,
                int(product_id),
                _expiry_for_grocy(code).isoformat(),
                _batch_label(code),
                datetime.now().isoformat(),
            ),
        )
    return key


def _release_blister(key):
    with sqlite3.connect(DB_FILE) as db:
        db.execute(
            "DELETE FROM medication_blisters "
            "WHERE idempotency_key=? AND status='pending'",
            (key,),
        )


def _commit_blister(key):
    with sqlite3.connect(DB_FILE) as db:
        db.execute(
            "UPDATE medication_blisters SET status='committed', committed_at=? "
            "WHERE idempotency_key=?",
            (datetime.now().isoformat(), key),
        )


def _finish_session(reason):
    session = _load_session()
    if not session:
        return {"handled": True, "status": "finished_empty", "reason": reason}
    current = session.get("current")
    if not current or int(current.get("blister_count", 0)) == 0:
        _clear_session()
        return {"handled": True, "status": "finished_empty", "reason": reason}
    count = int(current["blister_count"])
    total_units = float(current["total_units_per_pack"])
    units_per_blister = total_units / count
    if current.get("dedupe_capable", True):
        with sqlite3.connect(DB_FILE) as db:
            db.execute(
                "INSERT OR IGNORE INTO completed_medication_packages "
                "(package_fingerprint,product_id,blister_count,total_units,completed_at) "
                "VALUES (?,?,?,?,?)",
                (
                    current["package_fingerprint"],
                    int(current["product_id"]),
                    count,
                    total_units,
                    datetime.now().isoformat(),
                ),
            )
    result = {
        "handled": True,
        "status": "finished",
        "reason": reason,
        "product_id": int(current["product_id"]),
        "product_code": current["product_code"],
        "batch": current["batch"],
        "expiry": current["expiry"],
        "blister_count": count,
        "total_units": total_units,
        "units_per_blister": units_per_blister,
        "divides_evenly": abs(units_per_blister - round(units_per_blister)) < 0.000001,
    }
    _clear_session()
    logger.info(
        "Anlegemodus abgeschlossen: Produkt %s, %s Blister, %s Einheiten gesamt",
        result["product_id"],
        count,
        total_units,
    )
    return result


def _grocy_has_blister_booking(
    grocy_url, api_key, product_id, reservation
):
    """Verify the stock side effect when Grocy reports an error after printing."""
    headers = {"GROCY-API-KEY": api_key}
    marker = "Scan-ID " + str(reservation)
    try:
        response = requests.get(
            grocy_url.rstrip("/") + "/api/objects/stock_log",
            params={"order": "id:desc", "limit": 100},
            headers=headers,
            timeout=15,
        )
        if response.status_code != 200:
            logger.error(
                "Grocy-Nachkontrolle fehlgeschlagen, HTTP %s",
                response.status_code,
            )
            return False
        for row in response.json():
            if str(row.get("product_id")) != str(product_id):
                continue
            if str(row.get("transaction_type")) != "purchase":
                continue
            if str(row.get("undone", "0")).lower() in ("1", "true"):
                continue
            try:
                if float(row.get("amount", 0)) <= 0:
                    continue
            except (TypeError, ValueError):
                continue
            if marker in str(row.get("note") or ""):
                return True
    except Exception:
        logger.exception("Grocy-Nachkontrolle der Blisterbuchung fehlgeschlagen")
    return False


def _book_one_blister(code, session, grocy_url, api_key):
    current = session["current"]
    sequence = int(current["blister_count"]) + 1
    package_fingerprint = current["package_fingerprint"]
    reservation = _reserve_blister(
        package_fingerprint, sequence, current["product_id"], code
    )
    if reservation is None:
        logger.warning("Blister %s dieser Packung ist bereits reserviert", sequence)
        return {
            "handled": True,
            "status": "duplicate_blister",
            "sequence": sequence,
        }
    mapping = current.get("mapping", {})
    note_parts = [
        mapping.get("stock_note_prefix") or "Arzneimittelpackung",
        "Charge " + _batch_label(code),
        "MHD " + _expiry_label(code),
        "Blister " + str(sequence),
    ]
    if code.get("serial"):
        note_parts.append("Seriennummer " + str(code["serial"]))
    # The marker makes the operation idempotently verifiable. Grocy can create
    # stock and print its label, but still answer HTTP 400 when label delivery
    # fails during the final response handling.
    note_parts.append("Scan-ID " + reservation)
    payload = {
        "amount": 1,
        # 2999-12-31 is Grocy's "never expires / no date available" value.
        "best_before_date": _expiry_for_grocy(code).isoformat(),
        "transaction_type": "purchase",
        # Grocy 4.x: 2 means one adhesive stock label per unit. Since every
        # scan books amount=1, this creates exactly one uniquely consumable
        # blister label.
        "stock_label_type": 2,
        "note": "; ".join(note_parts),
    }
    if mapping.get("location_id") is not None:
        payload["location_id"] = int(mapping["location_id"])
    headers = {"GROCY-API-KEY": api_key, "Content-Type": "application/json"}
    try:
        response = requests.post(
            grocy_url.rstrip("/")
            + "/api/stock/products/"
            + str(current["product_id"])
            + "/add",
            json=payload,
            headers=headers,
            timeout=30,
        )
        if response.status_code != 200:
            if not _grocy_has_blister_booking(
                grocy_url,
                api_key,
                current["product_id"],
                reservation,
            ):
                _release_blister(reservation)
                logger.error(
                    "Blister konnte nicht eingebucht werden, HTTP %s: %s",
                    response.status_code,
                    response.text[:300],
                )
                return {
                    "handled": True,
                    "status": "error",
                    "http_status": response.status_code,
                }
            logger.warning(
                "Grocy antwortete HTTP %s nach bereits erfolgter Blisterbuchung; "
                "Buchung per Scan-ID bestaetigt",
                response.status_code,
            )
        _commit_blister(reservation)
        current["blister_count"] = sequence
        session["current"] = current
        _save_session(session)
        logger.info(
            "Blister %s fuer Produkt %s eingebucht, MHD %s",
            sequence,
            current["product_id"],
            _expiry_label(code),
        )
        if current.get("auto_finish_after_first"):
            return _finish_session("single_unit_complete")
        return {
            "handled": True,
            "status": "blister_booked",
            "sequence": sequence,
            "product_id": int(current["product_id"]),
            "total_units": float(current["total_units_per_pack"]),
        }
    except Exception:
        if _grocy_has_blister_booking(
            grocy_url,
            api_key,
            current["product_id"],
            reservation,
        ):
            logger.warning(
                "Verbindungsfehler nach bereits erfolgter Blisterbuchung; "
                "Buchung per Scan-ID bestaetigt"
            )
            _commit_blister(reservation)
            current["blister_count"] = sequence
            session["current"] = current
            _save_session(session)
            if current.get("auto_finish_after_first"):
                return _finish_session("single_unit_complete")
            return {
                "handled": True,
                "status": "blister_booked",
                "sequence": sequence,
                "product_id": int(current["product_id"]),
                "total_units": float(current["total_units_per_pack"]),
            }
        _release_blister(reservation)
        logger.exception("Fehler beim Blister-Einbuchen")
        return {"handled": True, "status": "error"}


def _strip_tags(value):
    value = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", html.unescape(value)).strip()


def _normalize_product_name(value):
    value = _strip_tags(value).replace("\u00ae", "").strip()
    value = re.sub(
        r"(?<=\d)\s*(mg|mcg|\u00b5g)\b",
        lambda match: " " + match.group(1).lower(),
        value,
        flags=re.I,
    )
    return re.sub(r"\s+", " ", value).strip()


def _research_from_shop_body(pzn, body, source, strict_blister=True):
    pzn_match = re.search(
        r'data-qa-id="product-attribute-pzn"[^>]*>([^<]+)', body, re.I | re.S
    )
    product_codes = re.findall(r"\d{7,13}", _strip_tags(pzn_match.group(1))) if pzn_match else []
    normalized_codes = [value.zfill(8) if len(value) <= 8 else value for value in product_codes]
    if pzn not in normalized_codes:
        raise MedicationResearchError("Produktseite bestaetigt die PZN nicht eindeutig")
    product = None
    scripts = re.findall(
        r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>',
        body,
        re.I | re.S,
    )
    for script in scripts:
        try:
            structured = json.loads(html.unescape(script))
        except Exception:
            continue
        nodes = structured.get("@graph", []) if isinstance(structured, dict) else []
        if isinstance(structured, dict) and not nodes:
            nodes = [structured]
        for node in nodes:
            if (
                isinstance(node, dict)
                and node.get("@type") == "Product"
                and str(node.get("sku", "")).zfill(8) == pzn
            ):
                product = node
                break
        if product:
            break
    if not product:
        heading_match = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.I | re.S)
        if heading_match and _strip_tags(heading_match.group(1)):
            product = {"name": _strip_tags(heading_match.group(1)), "sku": pzn}
    if not product or not _strip_tags(product.get("name")):
        raise MedicationResearchError("Produktname konnte nicht eindeutig gelesen werden")
    pack_match = re.search(
        r'Packungsgr(?:\u00f6|&ouml;|oe).{0,3}e(?:<!-- -->)?\s*:\s*'
        r'<span[^>]*>\s*([0-9]+(?:[,.][0-9]+)?)(?:\s*[^<]*)?</span>',
        body,
        re.I | re.S,
    )
    if not pack_match:
        raise MedicationResearchError("Packungsinhalt in Stueck konnte nicht eindeutig gelesen werden")
    total_units = float(pack_match.group(1).replace(",", "."))
    if total_units <= 0 or abs(total_units - round(total_units)) > 0.000001:
        raise MedicationResearchError("Packungsinhalt ist keine positive ganze Stueckzahl")
    name = _normalize_product_name(product["name"])
    form_match = re.search(
        r'<dt[^>]*>\s*Darreichung\s*</dt>\s*<dd[^>]*>(.*?)</dd>',
        body,
        re.I | re.S,
    )
    dosage_form = _strip_tags(form_match.group(1)) if form_match else ""
    unit_forms = (
        r"tablett|kapsel|dragee|granulat|beutel|sachet|suspension|"
        r"ampulle|viole|zaepfchen|z\u00e4pfchen|spritze|pen|injekt|insulin"
    )
    if strict_blister and not re.search(unit_forms, name + " " + dosage_form, re.I):
        raise MedicationResearchError("Produkt ist nicht eindeutig als zaehlbares Arzneimittel erkennbar")
    if dosage_form and dosage_form.lower() not in name.lower():
        name = name + " " + dosage_form
    manufacturer_match = re.search(
        r'<dt[^>]*>\s*Hersteller\s*</dt>\s*<dd[^>]*>(.*?)</dd>',
        body,
        re.I | re.S,
    )
    manufacturer = _strip_tags(manufacturer_match.group(1)) if manufacturer_match else ""
    page_eans = [value for value in normalized_codes if len(value) == 13]
    raw_ean = str(product.get("gtin13") or (page_eans[0] if page_eans else ""))
    if re.match(r"^\d{13}$", raw_ean) and _ean13_is_valid(raw_ean):
        ean = raw_ean
    else:
        ean = _pzn_ean(pzn)
    return {
        "pzn": pzn,
        "ean": ean,
        "name": name,
        "manufacturer": manufacturer,
        "total_units_per_pack": int(round(total_units)),
        "source": source,
    }


def _research_shop_apotheke(pzn):
    response = requests.get(
        RESEARCH_URL.format(pzn=pzn),
        headers={"User-Agent": "Mozilla/5.0 (Grocy medication scanner)"},
        timeout=30,
    )
    if response.status_code != 200:
        raise MedicationResearchError("Produktrecherche HTTP " + str(response.status_code))
    return _research_from_shop_body(
        pzn,
        response.text,
        getattr(response, "url", RESEARCH_URL.format(pzn=pzn)),
        strict_blister=True,
    )


def _unique_research_candidates(candidates):
    unique = []
    seen = set()
    for candidate in candidates:
        key = (
            candidate.get("pzn"),
            candidate.get("ean"),
            candidate.get("name"),
            int(candidate.get("total_units_per_pack") or 0),
        )
        if key in seen:
            continue
        seen.add(key)
        unique.append(candidate)
    return unique


def _research_shop_apotheke_candidates(pzn):
    response = requests.get(
        RESEARCH_URL.format(pzn=pzn),
        headers={"User-Agent": "Mozilla/5.0 (Grocy medication scanner)"},
        timeout=30,
    )
    if response.status_code != 200:
        raise MedicationResearchError("Produktrecherche HTTP " + str(response.status_code))
    source = getattr(response, "url", RESEARCH_URL.format(pzn=pzn))
    body = response.text
    candidates = []
    try:
        candidates.append(_research_from_shop_body(pzn, body, source, strict_blister=False))
    except MedicationResearchError:
        pass
    if candidates:
        return _unique_research_candidates(candidates)
    for match in re.finditer(r'/arzneimittel/(\d{5,8})/[^"\']+', body, re.I):
        candidate_pzn = match.group(1).zfill(8)
        if candidate_pzn == pzn or not _pzn_is_valid(candidate_pzn):
            continue
        try:
            other = requests.get(
                RESEARCH_URL.format(pzn=candidate_pzn),
                headers={"User-Agent": "Mozilla/5.0 (Grocy medication scanner)"},
                timeout=30,
            )
            if other.status_code == 200:
                candidates.append(
                    _research_from_shop_body(
                        candidate_pzn,
                        other.text,
                        getattr(other, "url", RESEARCH_URL.format(pzn=candidate_pzn)),
                        strict_blister=False,
                    )
                )
        except Exception:
            logger.debug("Kandidatenrecherche fuer PZN %s fehlgeschlagen", candidate_pzn)
    return _unique_research_candidates(candidates)


def _grocy_headers(api_key):
    return {"GROCY-API-KEY": api_key, "Content-Type": "application/json"}


def _grocy_get(grocy_url, api_key, path):
    response = requests.get(
        grocy_url.rstrip("/") + path,
        headers=_grocy_headers(api_key),
        timeout=30,
    )
    if response.status_code != 200:
        raise RuntimeError("Grocy-Abfrage HTTP " + str(response.status_code))
    return response.json()


def _grocy_create(grocy_url, api_key, object_name, payload):
    response = requests.post(
        grocy_url.rstrip("/") + "/api/objects/" + object_name,
        json=payload,
        headers=_grocy_headers(api_key),
        timeout=30,
    )
    if response.status_code not in (200, 201):
        raise RuntimeError("Grocy-Anlage HTTP " + str(response.status_code))
    result = response.json()
    object_id = result.get("created_object_id") if isinstance(result, dict) else None
    if not object_id:
        raise RuntimeError("Grocy hat keine neue Objekt-ID bestaetigt")
    return int(object_id)


def _lookup_existing_barcode_mapping(code, grocy_url, api_key):
    headers = _grocy_headers(api_key)
    for barcode in _barcode_lookup_values(code):
        try:
            response = requests.get(
                grocy_url.rstrip("/") + "/api/stock/products/by-barcode/" + barcode,
                headers=headers,
                timeout=30,
            )
        except Exception:
            logger.exception("Grocy-Barcode-Abfrage fehlgeschlagen: %s", barcode)
            continue
        if response.status_code != 200:
            continue
        product = response.json().get("product") or {}
        product_id = int(product.get("id") or 0)
        if product_id <= 0:
            continue
        mapping = {
            "product_id": product_id,
            "total_units_per_pack": 1,
            "location_id": product.get("location_id") or MEDICATION_LOCATION_ID,
            "product_name": product.get("name") or ("Produkt " + str(product_id)),
            "barcode": barcode,
            "auto_finish_after_first": True,
            "stock_note_prefix": "UDI-Einheit",
            "store_serial_in_note": True,
            "mapping_source": "grocy_barcode",
            "mapped_at": datetime.now().isoformat(),
        }
        data = _load_mappings()
        for key in _mapping_keys(code):
            data["mappings"][key] = mapping
        _atomic_json(MAPPING_FILE, data)
        logger.info(
            "GTIN %s ueber Grocy-Barcode %s auf Produkt %s gemappt",
            code.get("product_code"),
            barcode,
            product_id,
        )
        return mapping, "BARCODE:" + barcode
    return None, None


def _find_existing_medication_product(grocy_url, api_key, research):
    barcodes = _grocy_get(grocy_url, api_key, "/api/objects/product_barcodes")
    for barcode in barcodes:
        if str(barcode.get("barcode")) == research["ean"]:
            return int(barcode["product_id"])
    products = _grocy_get(grocy_url, api_key, "/api/objects/products")
    pzn_pattern = re.compile(r"(?:^|\D)" + re.escape(research["pzn"]) + r"(?:\D|$)")
    for product in products:
        if pzn_pattern.search(product.get("description") or "") and not int(product.get("no_own_stock") or 0):
            return int(product["id"])
    return None


def _product_payload(name, description, no_own_stock, parent_product_id=None):
    return {
        "name": name,
        "description": description,
        "product_group_id": MEDICATION_PRODUCT_GROUP_ID,
        "active": 1,
        "location_id": MEDICATION_LOCATION_ID,
        "qu_id_purchase": MEDICATION_QU_ID,
        "qu_id_stock": MEDICATION_QU_ID,
        "qu_id_consume": MEDICATION_QU_ID,
        "qu_id_price": MEDICATION_QU_ID,
        "min_stock_amount": 0,
        "default_best_before_days": 0,
        "default_best_before_days_after_open": 0,
        "default_best_before_days_after_freezing": 0,
        "default_best_before_days_after_thawing": 0,
        "parent_product_id": parent_product_id,
        "due_type": 1,
        "quick_consume_amount": 1,
        "quick_open_amount": 1,
        "default_stock_label_type": 2,
        "treat_opened_as_out_of_stock": 1,
        "no_own_stock": 1 if no_own_stock else 0,
        "default_purchase_price_type": 1,
    }


def _create_or_reuse_grocy_medication(grocy_url, api_key, research):
    product_id = _find_existing_medication_product(grocy_url, api_key, research)
    if product_id:
        return product_id, False
    products = _grocy_get(grocy_url, api_key, "/api/objects/products")
    parent_name = research["name"]
    parent_id = None
    for product in products:
        if product.get("name") == parent_name and int(product.get("no_own_stock") or 0):
            parent_id = int(product["id"])
            break
    if parent_id is None:
        parent_id = _grocy_create(
            grocy_url,
            api_key,
            "products",
            _product_payload(
                parent_name,
                "Medikamenten-Hauptprodukt; PZN {0}; automatisch aus einer eindeutig "
                "bestaetigten Online-Produktseite angelegt.".format(research["pzn"]),
                True,
            ),
        )
    child_name = parent_name + " - Blister"
    description = "PZN {0}; Verkaufspackung: {1} Stueck. Bestandseinheit: 1 " \
                  "vollstaendiger Blister.".format(
                      research["pzn"], research["total_units_per_pack"]
                  )
    if research.get("manufacturer"):
        description = "PZN {0}; Hersteller: {1}; Verkaufspackung: {2} Stueck. " \
                      "Bestandseinheit: 1 vollstaendiger Blister.".format(
                          research["pzn"],
                          research["manufacturer"],
                          research["total_units_per_pack"],
                      )
    product_id = _grocy_create(
        grocy_url,
        api_key,
        "products",
        _product_payload(child_name, description, False, parent_id),
    )
    _grocy_create(
        grocy_url,
        api_key,
        "product_barcodes",
        {
            "product_id": product_id,
            "barcode": research["ean"],
            "qu_id": MEDICATION_QU_ID,
            "amount": 1,
        },
    )
    return product_id, True


def _research_and_register(code, grocy_url, api_key):
    pzn = code.get("pzn")
    if not pzn:
        raise RuntimeError("DataMatrix enthaelt keine PZN")
    research = _research_shop_apotheke(pzn)
    product_id, created = _create_or_reuse_grocy_medication(
        grocy_url, api_key, research
    )
    data = _load_mappings()
    mapping = {
        "product_id": product_id,
        "total_units_per_pack": research["total_units_per_pack"],
        "location_id": MEDICATION_LOCATION_ID,
        "pzn": pzn,
        "ean": research["ean"],
        "product_name": research["name"],
        "research_source": research["source"],
        "researched_at": datetime.now().isoformat(),
    }
    data["mappings"]["PZN:" + pzn] = mapping
    _atomic_json(MAPPING_FILE, data)
    logger.info(
        "PZN %s eindeutig recherchiert und Produkt %s %s",
        pzn,
        product_id,
        "neu angelegt" if created else "wiederverwendet",
    )
    return mapping


def _register_research_mapping(code, research, grocy_url, api_key):
    pzn = code.get("pzn") or research.get("pzn")
    if not pzn:
        raise RuntimeError("DataMatrix enthaelt keine PZN")
    product_id, created = _create_or_reuse_grocy_medication(
        grocy_url, api_key, research
    )
    data = _load_mappings()
    mapping = {
        "product_id": product_id,
        "total_units_per_pack": research["total_units_per_pack"],
        "location_id": MEDICATION_LOCATION_ID,
        "pzn": pzn,
        "ean": research["ean"],
        "product_name": research["name"],
        "research_source": research["source"],
        "researched_at": datetime.now().isoformat(),
    }
    data["mappings"]["PZN:" + pzn] = mapping
    if research.get("pzn") and research["pzn"] != pzn:
        data["mappings"]["PZN:" + research["pzn"]] = mapping
    _atomic_json(MAPPING_FILE, data)
    logger.info(
        "PZN %s per Auswahl registriert und Produkt %s %s",
        pzn,
        product_id,
        "neu angelegt" if created else "wiederverwendet",
    )
    return mapping


def _start_medication_session(code, mapping, mapping_key, grocy_url, api_key, raw=None):
    package_fingerprint = _package_fingerprint(code)
    product_id = int(mapping["product_id"])
    if _supports_package_dedupe(code):
        completed = _completed_package(package_fingerprint)
        if completed:
            logger.info("Abgeschlossene Medikamentenpackung erneut gescannt, buche aus")
            _ensure_product_barcode_aliases(raw, code, completed["product_id"], grocy_url, api_key)
            return _consume_medication_product(completed["product_id"], grocy_url, api_key)
    _ensure_product_barcode_aliases(raw, code, product_id, grocy_url, api_key)
    total_units = float(mapping["total_units_per_pack"])
    if product_id <= 0 or total_units <= 0:
        raise ValueError("Ungueltige Medikamentenzuordnung fuer " + mapping_key)
    session = {
        "started_at": datetime.now().isoformat(),
        "current": {
            "package_fingerprint": package_fingerprint,
            "scan_identity": _scan_identity(code),
            "dedupe_capable": _supports_package_dedupe(code),
            "product_id": product_id,
            "product_code": code["product_code"],
            "batch": _batch_label(code),
            "expiry": _expiry_label(code),
            "total_units_per_pack": total_units,
            "blister_count": 0,
            "mapping": mapping,
            "auto_finish_after_first": bool(mapping.get("auto_finish_after_first")),
        },
    }
    _save_session(session)
    return _book_one_blister(code, session, grocy_url, api_key)


def _handle_selection_code(raw, grocy_url, api_key):
    request, candidate = _find_selection(raw)
    if not request or not candidate:
        return {
            "handled": True,
            "status": "selection_not_found",
            "selection_code": raw.strip(),
        }
    code = parse_medication(request["raw"])
    mapping = _register_research_mapping(code, candidate, grocy_url, api_key)
    _clear_selection(request["pzn"])
    result = _start_medication_session(
        code, mapping, "PZN:" + request["pzn"], grocy_url, api_key, raw=request.get("raw")
    )
    result["selected_product"] = candidate.get("name")
    result["selection_code"] = candidate.get("selection_code")
    return result


def handle_scanner_input(raw, grocy_url, api_key):
    raw = raw.rstrip("\r\n")
    if raw.startswith(SELECTION_PREFIX):
        return _handle_selection_code(raw, grocy_url, api_key)
    if raw == CONTROL_START:
        return {"handled": True, "status": "start_code_not_needed"}
    if raw == CONTROL_DONE:
        return _finish_session("control_done")
    session = _load_session()
    current = session.get("current") if session else None
    if not looks_like_medication(raw):
        if current:
            return _finish_session("different_code")
        return None
    try:
        code = parse_medication(raw)
    except MedicationParseError as exc:
        digest = hashlib.sha256(raw.encode("utf-8", errors="ignore")).hexdigest()[:12]
        _write_invalid_scan(raw, digest, str(exc))
        logger.error("Medikamenten-DataMatrix unklar (%s): %s", digest, exc)
        return {"handled": True, "status": "invalid", "message": str(exc)}
    scan_identity = _scan_identity(code)
    if current:
        if scan_identity != current.get("scan_identity"):
            return _finish_session("different_medication_code")
        return _book_one_blister(code, session, grocy_url, api_key)
    package_fingerprint = _package_fingerprint(code)
    if _supports_package_dedupe(code):
        completed = _completed_package(package_fingerprint)
        if completed:
            logger.info("Abgeschlossene Medikamentenpackung erneut gescannt, buche aus")
            _ensure_product_barcode_aliases(raw, code, completed["product_id"], grocy_url, api_key)
            return _consume_medication_product(completed["product_id"], grocy_url, api_key)
    mappings = _load_mappings().get("mappings", {})
    mapping = None
    mapping_key = _mapping_keys(code)[0]
    for candidate in _mapping_keys(code):
        if candidate in mappings:
            mapping = mappings[candidate]
            mapping_key = candidate
            break
    if not mapping:
        mapping, mapping_key = _lookup_existing_barcode_mapping(code, grocy_url, api_key)
    if not mapping:
        if not code.get("pzn"):
            _save_pending(code)
            logger.warning("Keine Grocy-Barcode-Zuordnung fuer %s gefunden", _key(code))
            return {
                "handled": True,
                "status": "research_required",
                "key": _key(code),
                "pzn": None,
                "expiry": _expiry_label(code),
                "message": "Keine PZN enthalten und kein passender Grocy-Barcode gefunden.",
            }
        try:
            mapping = _research_and_register(code, grocy_url, api_key)
            mapping_key = "PZN:" + code["pzn"]
        except Exception as exc:
            _save_pending(code)
            candidates = []
            if code.get("pzn"):
                try:
                    candidates = _research_shop_apotheke_candidates(code["pzn"])
                except Exception:
                    logger.exception("Kandidatenrecherche fehlgeschlagen: %s", mapping_key)
            if candidates:
                printable = _save_selection_request(raw, code, candidates)
                logger.warning(
                    "PZN %s braucht Auswahl, %s Kandidaten gedruckt",
                    code.get("pzn"),
                    len(printable),
                )
                return {
                    "handled": True,
                    "status": "selection_required",
                    "key": mapping_key,
                    "pzn": code.get("pzn"),
                    "expiry": _expiry_label(code),
                    "message": str(exc),
                    "candidates": printable,
                }
            logger.exception("Automatische Medikamentenrecherche fehlgeschlagen: %s", mapping_key)
            return {
                "handled": True,
                "status": "research_required",
                "key": mapping_key,
                "pzn": code.get("pzn"),
                "expiry": _expiry_label(code),
                "message": str(exc),
            }
    return _start_medication_session(code, mapping, mapping_key, grocy_url, api_key, raw=raw)


def register_mapping(key, product_id, total_units):
    product_id = int(product_id)
    total_units = float(total_units)
    if product_id <= 0 or total_units <= 0 or ":" not in key:
        raise ValueError("Ungueltige Zuordnung")
    data = _load_mappings()
    data["mappings"][key] = {
        "product_id": product_id,
        "total_units_per_pack": total_units,
    }
    _atomic_json(MAPPING_FILE, data)
    print("Zuordnung gespeichert:", key)


def show_pending():
    if os.path.exists(PENDING_FILE):
        with open(PENDING_FILE, "r", encoding="utf-8") as handle:
            print(handle.read())
    else:
        print('{"pending": {}}')


def self_test():
    raw = "]d201014501234567821726123110CHARGE-7" + GS + "21SERIAL-99"
    parsed = parse_medication(raw)
    assert parsed["product_code"] == "01450123456782"
    assert parsed["expiry"].isoformat() == "2026-12-31"
    ppn = "[)>" + RS + "06" + GS + "9N1101234567890" + GS
    ppn += "1TCHARGE7" + GS + "D261231" + GS + "SSERIAL99" + RS + EOT
    parsed = parse_medication(ppn)
    assert parsed["code_type"] == "PPN"
    assert parsed["expiry"].isoformat() == "2026-12-31"
    assert is_control_code(CONTROL_DONE)
    print("SELF_TEST_OK")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--show-pending", action="store_true")
    parser.add_argument(
        "--register", nargs=3, metavar=("KEY", "PRODUCT_ID", "TOTAL_UNITS")
    )
    args = parser.parse_args()
    if args.show_pending:
        show_pending()
    elif args.register:
        register_mapping(args.register[0], args.register[1], args.register[2])
    else:
        self_test()


if __name__ == "__main__":
    main()

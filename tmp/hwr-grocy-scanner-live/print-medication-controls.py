#!/usr/bin/env python3
"""Print optional medication control labels as adhesive labels."""

import os

import requests

CONTROL_DONE = "MED-FERTIG"
CONTROL_REPRINT = "MED-NACHDRUCK"
LABEL_WEBHOOK = os.environ.get(
    "GROCY_LABEL_WEBHOOK", "http://10.1.10.100:8013/api/print/grocy"
)


def print_control_label(title, code, font_size="24"):
    payload = {
        "product": title,
        "grocycode": code,
        "font_family": "DejaVu Sans (Book)",
        "label_size": "40x23",
        "font_size": font_size,
    }
    response = requests.post(LABEL_WEBHOOK, data=payload, timeout=30)
    response.raise_for_status()
    result = response.json()
    if not result.get("success"):
        raise RuntimeError(result.get("error", "Etikettendruck fehlgeschlagen"))
    return result


def print_finish_label():
    return print_control_label("FERTIG", CONTROL_DONE, "30")


def print_reprint_label():
    return print_control_label("NACHDRUCK", CONTROL_REPRINT, "24")


if __name__ == "__main__":
    print_finish_label()
    print_reprint_label()
    print("CONTROL_LABELS_PRINTED")

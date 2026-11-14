#!/usr/bin/env python3
import serial
import requests
import time
import logging
import socket
import os
from datetime import datetime
from grocy_medication import handle_scanner_input

SERIAL_PORT = '/dev/ttyACM0'
BAUD_RATE = 9600
GROCY_URL = 'http://10.1.200.101:9283'
API_KEY = 'uDRkJtrZU5o9TZnxaavqxIiyuFeqFKtwNY0b4b80cAwISENZgW'
RECEIPT_PRINTER_IP = '10.1.100.11'
RECEIPT_PRINTER_PORT = 9100
STATE_DIR = os.environ.get('GROCY_SCANNER_STATE_DIR', '/var/lib/grocy-scanner')
MEDICATION_REPRINT_MODE_FILE = os.path.join(STATE_DIR, 'medication-reprint-next')
MEDICATION_REPRINT_CODE = 'MED-NACHDRUCK'

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def get_stock_amount(product_id):
    "Holt den aktuellen Bestand eines Produkts"
    headers = {'GROCY-API-KEY': API_KEY}
    try:
        url = f'{GROCY_URL}/api/stock/products/{product_id}'
        response = requests.get(url, headers=headers, timeout=10)
        if response.status_code == 200:
            data = response.json()
            return int(data.get('stock_amount', 0))
    except Exception as e:
        logger.error(f'Fehler beim Bestand abrufen: {e}')
    return 0

def print_receipt(product_name, amount=1, remaining_stock=None):
    try:
        ESC = b'\x1b'
        GS = b'\x1d'
        init = ESC + b'@'
        center = ESC + b'a\x01'
        left = ESC + b'a\x00'
        bold_on = ESC + b'E\x01'
        bold_off = ESC + b'E\x00'
        double_height = GS + b'!\x10'
        normal_size = GS + b'!\x00'
        cut = GS + b'V\x00'
        lf = b'\n'

        receipt = b''
        receipt += init
        receipt += center
        receipt += lf
        receipt += b'       .---------.' + lf
        receipt += b'      /   O   O   \\' + lf
        receipt += b'     |      <      |' + lf
        receipt += b'     |    \\___/    |' + lf
        receipt += b'      \\___________/' + lf
        receipt += b'' + lf
        receipt += b'    * NOM NOM NOM *' + lf
        receipt += lf
        receipt += bold_on + double_height
        receipt += b'  AUSGEBUCHT' + lf
        receipt += normal_size + bold_off
        receipt += lf
        receipt += left
        receipt += b'Datum: ' + datetime.now().strftime('%d.%m.%Y %H:%M').encode() + lf
        receipt += b'--------------------------------' + lf
        receipt += bold_on
        receipt += product_name.encode('cp437', errors='replace') + lf
        receipt += bold_off
        receipt += b'Menge: ' + str(amount).encode() + lf
        receipt += b'--------------------------------' + lf
        
        # Restbestand anzeigen
        if remaining_stock is not None:
            receipt += lf
            receipt += bold_on
            receipt += b'Restbestand: ' + str(remaining_stock).encode() + lf
            receipt += bold_off
            if remaining_stock == 0:
                receipt += lf
                receipt += center
                receipt += b'*** LEER - NACHBESTELLEN! ***' + lf
                receipt += left
            elif remaining_stock <= 3:
                receipt += lf
                receipt += center
                receipt += b'** Fast leer - bald kaufen **' + lf
                receipt += left
        
        receipt += b'--------------------------------' + lf
        receipt += lf
        receipt += center
        receipt += b'    Guten Appetit!' + lf
        receipt += lf + lf + lf + lf + lf
        receipt += cut

        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(5)
        sock.connect((RECEIPT_PRINTER_IP, RECEIPT_PRINTER_PORT))
        sock.sendall(receipt)
        sock.close()
        logger.info(f'Bon gedruckt fuer: {product_name} (Restbestand: {remaining_stock})')
        return True
    except Exception as e:
        logger.error(f'Fehler beim Bon-Druck: {e}')
        return False



def print_medication_selection_labels(result):
    try:
        import os
        import requests
        webhook = os.environ.get(
            "GROCY_LABEL_WEBHOOK", "http://10.1.10.100:8013/api/print/grocy"
        )
        for index, candidate in enumerate(result.get("candidates") or [], start=1):
            label = "AUSWAHL {0}: {1}".format(
                index, str(candidate.get("name") or candidate.get("pzn") or "")[:34]
            )
            payload = {
                "product": label,
                "grocycode": str(candidate.get("selection_code")),
                "font_family": "DejaVu Sans (Book)",
                "label_size": "40x23",
                "font_size": "18",
            }
            response = requests.post(webhook, data=payload, timeout=30)
            response.raise_for_status()
    except Exception as exc:
        print_medication_message("AUSWAHL-LABEL FEHLER", [
            "Auswahlcodes konnten nicht gedruckt werden.",
            str(exc),
        ])


def print_medication_message(title, lines):
    "Druckt eine kurze Status- oder Abschlussmeldung auf dem Bon-Drucker"
    try:
        ESC = b'\x1b'
        GS = b'\x1d'
        receipt = ESC + b'@'
        receipt += ESC + b'a\x01'
        receipt += ESC + b'E\x01' + GS + b'!\x10'
        receipt += title.encode('cp437', errors='replace') + b'\n'
        receipt += GS + b'!\x00' + ESC + b'E\x00'
        receipt += b'\n'
        receipt += ESC + b'a\x00'
        for line in lines:
            receipt += str(line).encode('cp437', errors='replace') + b'\n'
        receipt += b'\n\n\n\n\n' + GS + b'V\x00'
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(5)
        sock.connect((RECEIPT_PRINTER_IP, RECEIPT_PRINTER_PORT))
        sock.sendall(receipt)
        sock.close()
        return True
    except Exception as e:
        logger.error(f'Fehler beim Medikamenten-Bon: {e}')
        return False


def report_medication_result(result):
    status = result.get('status')
    if status == 'finished':
        value = float(result.get('units_per_blister', 0))
        total = float(result.get('total_units', 0))
        per_blister = str(int(round(value))) if result.get('divides_evenly') else f'{value:.2f}'
        total_display = str(int(round(total))) if abs(total - round(total)) < 0.000001 else f'{total:.2f}'
        lines = [
            'Blister: ' + str(result.get('blister_count')),
            'Gesamtinhalt: ' + total_display,
            'Je Blister: ' + per_blister,
            'MHD: ' + str(result.get('expiry')),
        ]
        if not result.get('divides_evenly'):
            lines.append('ACHTUNG: Aufteilung pruefen')
        print_medication_message('EINBUCHEN FERTIG', lines)
    elif status == 'research_required':
        print_medication_message('PRODUKTRECHERCHE', [
            'Neue Medikamentenpackung erkannt.',
            'PZN: ' + str(result.get('pzn') or result.get('key')),
            'Recherche/Anlage fehlgeschlagen.',
            str(result.get('message') or 'Noch nicht eingebucht.'),
        ])
    elif status == 'selection_required':
        lines = [
            'PZN: ' + str(result.get('pzn') or result.get('key')),
            'Variante auswaehlen und Barcode scannen:',
        ]
        for index, candidate in enumerate(result.get('candidates') or [], start=1):
            lines.append(str(index) + ': ' + str(candidate.get('name') or '')[:38])
            lines.append('   ' + str(candidate.get('total_units_per_pack')) + ' St - ' + str(candidate.get('selection_code')))
        print_medication_message('AUSWAHL NOETIG', lines)
        print_medication_selection_labels(result)
    elif status == 'consumed':
        remaining = result.get('remaining_stock')
        remaining_display = '-' if remaining is None else str(int(remaining) if abs(float(remaining) - round(float(remaining))) < 0.000001 else round(float(remaining), 2))
        print_receipt(str(result.get('product_name') or ('Produkt ' + str(result.get('product_id')))), 1, remaining_display)
    elif status in ('start_code_not_needed', 'finished_empty', 'blister_booked'):
        return
    elif status in ('invalid', 'duplicate_package', 'duplicate_blister', 'error', 'consume_error'):
        print_medication_message('NICHT EINGEBUCHT', [
            'Status: ' + str(status),
        ])

def get_product_name(product_id):
    headers = {'GROCY-API-KEY': API_KEY}
    try:
        url = f'{GROCY_URL}/api/objects/products/{product_id}'
        response = requests.get(url, headers=headers, timeout=10)
        if response.status_code == 200:
            return response.json().get('name', f'Produkt {product_id}')
    except:
        pass
    return f'Produkt {product_id}'

def get_product(product_id):
    headers = {'GROCY-API-KEY': API_KEY}
    try:
        response = requests.get(f'{GROCY_URL}/api/objects/products/{product_id}', headers=headers, timeout=10)
        if response.status_code == 200:
            return response.json()
    except Exception as e:
        logger.error(f'Produktdaten konnten nicht gelesen werden: {e}')
    return None


def is_medication_product(product_id):
    product = get_product(product_id)
    try:
        return product is not None and int(product.get('product_group_id') or 0) == 14
    except Exception:
        return False


def enable_medication_reprint_mode():
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(MEDICATION_REPRINT_MODE_FILE, 'w', encoding='utf-8') as handle:
        handle.write(datetime.now().isoformat())
    print_medication_message('NACHDRUCK BEREIT', [
        'Jetzt genau ein altes Medikamentenetikett scannen.',
        'Danach ist der Nachdruckmodus wieder aus.',
    ])
    logger.info('Medikamenten-Nachdruckmodus fuer naechsten Scan aktiviert')
    return True


def consume_medication_reprint_mode():
    if not os.path.exists(MEDICATION_REPRINT_MODE_FILE):
        return False
    try:
        os.unlink(MEDICATION_REPRINT_MODE_FILE)
    except FileNotFoundError:
        pass
    return True


def find_stock_entry_id(product_id, stock_id):
    headers = {'GROCY-API-KEY': API_KEY}
    try:
        response = requests.get(f'{GROCY_URL}/api/objects/stock', headers=headers, timeout=15)
        if response.status_code != 200:
            logger.error(f'Grocy-Stock konnte nicht gelesen werden: {response.status_code} - {response.text}')
            return None
        for row in response.json():
            if str(row.get('product_id')) == str(product_id) and str(row.get('stock_id')) == str(stock_id):
                return int(row['id'])
    except Exception as e:
        logger.error(f'Stockeintrag konnte nicht gesucht werden: {e}')
    return None


def reprint_stock_label(stock_entry_id):
    headers = {'GROCY-API-KEY': API_KEY}
    try:
        response = requests.post(f'{GROCY_URL}/api/stock/entry/{stock_entry_id}/printlabel', headers=headers, timeout=30)
        if response.status_code in (404, 405):
            response = requests.get(f'{GROCY_URL}/api/stock/entry/{stock_entry_id}/printlabel', headers=headers, timeout=30)
        if response.status_code == 200:
            logger.info(f'Grocy-Stocklabel fuer Eintrag {stock_entry_id} nachgedruckt')
            return True
        logger.error(f'Grocy-Stocklabel konnte nicht gedruckt werden: {response.status_code} - {response.text}')
    except Exception as e:
        logger.error(f'Fehler beim Grocy-Label-Nachdruck: {e}')
    return False


def handle_medication_label_reprint(product_id, stock_id):
    if not stock_id or not is_medication_product(product_id):
        return False
    product_name = get_product_name(product_id)
    stock_entry_id = find_stock_entry_id(product_id, stock_id)
    if stock_entry_id is None:
        logger.warning(f'Medikamenten-Stocklabel nicht gefunden: Produkt {product_id}, stock_id {stock_id}')
        print_medication_message('ETIKETT NICHT GEFUNDEN', [
            product_name,
            'Stock-ID: ' + str(stock_id),
            'Eventuell schon ausgebucht.',
        ])
        return True
    if reprint_stock_label(stock_entry_id):
        print_medication_message('ETIKETT NACHDRUCK', [
            product_name,
            'Stock-ID: ' + str(stock_id),
            'Altes Etikett jetzt ersetzen.',
        ])
    else:
        print_medication_message('NACHDRUCK FEHLER', [
            product_name,
            'Stock-ID: ' + str(stock_id),
        ])
    return True

def consume_product(barcode):
    headers = {
        'GROCY-API-KEY': API_KEY,
        'Content-Type': 'application/json'
    }

    if barcode == MEDICATION_REPRINT_CODE:
        return enable_medication_reprint_mode()

    if barcode.startswith('grcy:'):
        parts = barcode.split(':')
        if len(parts) >= 3 and parts[1] == 'p':
            product_id = parts[2]
            stock_entry_id = parts[3] if len(parts) > 3 else None
            if consume_medication_reprint_mode() and handle_medication_label_reprint(product_id, stock_entry_id):
                return True
            product_name = get_product_name(product_id)
            url = f'{GROCY_URL}/api/stock/products/{product_id}/consume'
            if stock_entry_id:
                data = {'amount': 1, 'spoiled': False, 'transaction_type': 'consume', 'stock_entry_id': stock_entry_id}
            else:
                data = {'amount': 1, 'spoiled': False, 'transaction_type': 'consume'}
            try:
                response = requests.post(url, json=data, headers=headers, timeout=10)
                if response.status_code == 200:
                    logger.info(f'Produkt {product_name} erfolgreich ausgebucht')
                    # Restbestand abrufen und auf Bon drucken
                    remaining = get_stock_amount(product_id)
                    print_receipt(product_name, 1, remaining)
                    return True
                else:
                    logger.error(f'Fehler beim Ausbuchen: {response.status_code} - {response.text}')
                    return False
            except Exception as e:
                logger.error(f'Fehler: {e}')
                return False
    else:
        try:
            url = f'{GROCY_URL}/api/stock/products/by-barcode/{barcode}'
            response = requests.get(url, headers=headers, timeout=10)
            if response.status_code == 200:
                product_data = response.json()
                product_id = product_data['product']['id']
                product_name = product_data['product']['name']
                url = f'{GROCY_URL}/api/stock/products/{product_id}/consume'
                data = {'amount': 1, 'spoiled': False, 'transaction_type': 'consume'}
                response = requests.post(url, json=data, headers=headers, timeout=10)
                if response.status_code == 200:
                    logger.info(f'Produkt {product_name} ausgebucht')
                    # Restbestand abrufen und auf Bon drucken
                    remaining = get_stock_amount(product_id)
                    print_receipt(product_name, 1, remaining)
                    return True
                else:
                    logger.error(f'Fehler beim Ausbuchen: {response.text}')
                    return False
            else:
                logger.warning(f'Produkt mit Barcode {barcode} nicht gefunden')
                return False
        except Exception as e:
            logger.error(f'Fehler: {e}')
            return False
    return False

def main():
    logger.info(f'Starte Barcode-Scanner auf {SERIAL_PORT}')
    while True:
        try:
            with serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1) as ser:
                logger.info('Scanner verbunden')
                while True:
                    line = ser.readline().decode('utf-8', errors='ignore').rstrip('\r\n')
                    if line:
                        try:
                            result = handle_scanner_input(line, GROCY_URL, API_KEY)
                            if result is None:
                                logger.info(f'Barcode gescannt: {line}')
                                consume_product(line)
                            else:
                                logger.info('Medikamenten-Ablauf: %s', result.get('status'))
                                report_medication_result(result)
                        except Exception as e:
                            logger.error(f'Fehler beim Medikamenten-Scan: {e}')
        except serial.SerialException as e:
            logger.error(f'Serial Fehler: {e}')
            time.sleep(5)
        except KeyboardInterrupt:
            logger.info('Beendet')
            break

if __name__ == '__main__':
    main()

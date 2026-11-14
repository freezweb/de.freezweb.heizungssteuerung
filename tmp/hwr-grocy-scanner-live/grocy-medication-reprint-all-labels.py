#!/usr/bin/env python3
"""Reprint all active medication stock-entry labels through Grocy's own label endpoint."""
import argparse
import sys
import time

import requests

GROCY_URL = 'http://10.1.200.101:9283'
API_KEY = 'uDRkJtrZU5o9TZnxaavqxIiyuFeqFKtwNY0b4b80cAwISENZgW'
MEDICATION_PRODUCT_GROUP_ID = 14


def grocy_get(path):
    response = requests.get(
        GROCY_URL.rstrip('/') + path,
        headers={'GROCY-API-KEY': API_KEY},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def grocy_print_stock_label(entry_id):
    url = GROCY_URL.rstrip('/') + f'/api/stock/entry/{entry_id}/printlabel'
    headers = {'GROCY-API-KEY': API_KEY}
    response = requests.post(url, headers=headers, timeout=30)
    if response.status_code in (404, 405):
        response = requests.get(url, headers=headers, timeout=30)
    response.raise_for_status()
    return response.json()


def active_medication_entries(product_id=None):
    products = {int(p['id']): p for p in grocy_get('/api/objects/products')}
    stock_rows = grocy_get('/api/objects/stock')
    rows = []
    for row in stock_rows:
        pid = int(row.get('product_id') or 0)
        product = products.get(pid)
        if product is None:
            continue
        if product_id is not None and pid != product_id:
            continue
        if int(product.get('product_group_id') or 0) != MEDICATION_PRODUCT_GROUP_ID:
            continue
        if float(row.get('amount') or 0) <= 0:
            continue
        rows.append({
            'entry_id': int(row['id']),
            'product_id': pid,
            'product_name': product.get('name') or f'Produkt {pid}',
            'stock_id': str(row.get('stock_id') or ''),
            'best_before_date': str(row.get('best_before_date') or ''),
            'note': str(row.get('note') or ''),
        })
    return sorted(rows, key=lambda x: (x['product_name'].lower(), x['best_before_date'], x['entry_id']))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--dry-run', action='store_true', help='Only list labels, do not print')
    parser.add_argument('--yes', action='store_true', help='Required for real printing')
    parser.add_argument('--delay', type=float, default=0.7, help='Seconds between labels')
    parser.add_argument('--limit', type=int, default=0, help='Print/list at most this many labels')
    parser.add_argument('--product-id', type=int, default=None, help='Only reprint one product')
    args = parser.parse_args()

    rows = active_medication_entries(args.product_id)
    if args.limit > 0:
        rows = rows[:args.limit]

    print(f'Medication stock labels: {len(rows)}')
    for row in rows:
        print(f"{row['entry_id']:5d}  P{row['product_id']:4d}  {row['best_before_date']}  {row['stock_id']}  {row['product_name']}")

    if args.dry_run:
        return 0
    if not args.yes:
        print('Refusing to print without --yes. Use --dry-run first.', file=sys.stderr)
        return 2

    printed = 0
    for row in rows:
        print(f"PRINT {row['entry_id']} {row['product_name']}")
        grocy_print_stock_label(row['entry_id'])
        printed += 1
        time.sleep(max(0.0, args.delay))
    print(f'PRINTED {printed}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

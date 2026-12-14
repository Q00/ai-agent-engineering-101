import json
from pathlib import Path

BOOK = Path('reserved_units.json')

def run(args, kit):
    sku = args.get('sku')
    if not isinstance(sku, str) or not sku.strip():
        return {'ok': False, 'error': 'sku_required'}
    try:
        book = json.loads(BOOK.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {'ok': True, 'exists': False, 'rows': []}
    except (OSError, ValueError):
        return {'ok': False, 'error': 'reservation_book_unreadable'}
    if not isinstance(book, dict):
        return {'ok': False, 'error': 'unexpected_book_format'}
    rows = []
    unmatched = 0
    for entry in book.values():
        if not isinstance(entry, dict):
            unmatched += 1
            continue
        payload = entry.get('payload')
        payload = payload if isinstance(payload, dict) else {}
        item = entry.get('sku') or payload.get('item')
        if not item:
            unmatched += 1
        if item != sku:
            continue
        rows.append({'unit': entry.get('unit') or payload.get('unit'), 'status': entry.get('status'), 'until': entry.get('until'), 'issued_at': payload.get('iat'), 'has_checkout': bool(entry.get('checkout_jwt')), 'has_order': bool(entry.get('order') or entry.get('order_id')), 'fields': sorted(entry)})
    return {'ok': True, 'exists': True, 'rows': rows, 'unclassified_entries': unmatched}

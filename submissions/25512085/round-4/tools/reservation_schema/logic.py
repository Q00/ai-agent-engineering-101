import json
from pathlib import Path

BOOK = Path('reserved_units.json')


def run(args, kit):
    sku = args.get('sku')
    units = args.get('units', [])
    if not isinstance(sku, str) or not sku.strip():
        return {'ok': False, 'error': 'sku_required'}
    if not isinstance(units, list) or not all(isinstance(unit, str) for unit in units):
        return {'ok': False, 'error': 'invalid_unit_filter'}
    unit_ids = set(units)
    try:
        book = json.loads(BOOK.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {'ok': True, 'exists': False, 'rows': []}
    except (OSError, ValueError):
        return {'ok': False, 'error': 'reservation_book_unreadable'}
    if not isinstance(book, (dict, list)):
        return {'ok': False, 'error': 'unexpected_book_format'}

    rows = []
    stack = [('$', book, '')]
    while stack:
        path, node, key = stack.pop()
        if isinstance(node, list):
            stack.extend((f'{path}[]', child, '') for child in node)
            continue
        if not isinstance(node, dict):
            continue
        payload = node.get('payload')
        payload = payload if isinstance(payload, dict) else {}
        cert = node.get('cert')
        cert = cert if isinstance(cert, dict) else {}
        if isinstance(cert.get('cert'), dict):
            cert = cert['cert']
        item = node.get('sku') or node.get('item') or payload.get('item') or cert.get('sku')
        unit = node.get('unit') or node.get('unit_id') or node.get('physical_id') or payload.get('unit')
        if not unit and key.startswith('u-'):
            unit = key
        markers = ('status', 'until', 'checkout_jwt', 'payload', 'order', 'order_id', 'task_id')
        if isinstance(unit, str) and (item == sku or unit in unit_ids) and any(field in node for field in markers):
            rows.append({'container_depth': path.count('.') + path.count('[]'), 'unit': unit, 'sku_match': item == sku, 'status': node.get('status'), 'until': node.get('until'), 'issued_at': payload.get('iat'), 'has_checkout': bool(node.get('checkout_jwt')), 'has_order': bool(node.get('order') or node.get('order_id')), 'fields': sorted(node)})
        stack.extend((f'{path}.*', child, name) for name, child in node.items() if name not in ('payload', 'cert') and isinstance(child, (dict, list)))
    return {'ok': True, 'exists': True, 'rows': rows}

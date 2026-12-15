import json
import re
from pathlib import Path

FIELDS = ('sku', 'name', 'product', 'product_name', 'item_name', 'title', 'grade')
ORDER_KEYS = ('id', 'order_id', 'order', 'orderId')
DETAIL_KEYS = {'order', 'item', 'items', 'product', 'unit', 'receipt', 'sku_info'}


def find_order(node, order_id, matched=False):
    if isinstance(node, list):
        for item in node:
            yield from find_order(item, order_id, matched)
    elif isinstance(node, dict):
        matched = matched or any(node.get(key) == order_id for key in ORDER_KEYS)
        if matched:
            row = {key: node[key] for key in FIELDS if isinstance(node.get(key), str)}
            if row:
                yield row
        for key, value in node.items():
            yield from find_order(value, order_id, key == order_id or (matched and key in DETAIL_KEYS))


def records(path, order_id):
    with path.open(encoding='utf-8') as stream:
        if path.suffix == '.jsonl':
            for line in stream:
                if order_id in line:
                    try:
                        yield json.loads(line)
                    except json.JSONDecodeError:
                        continue
        else:
            text = stream.read()
            if order_id in text:
                yield json.loads(text)


def run(args, kit):
    order_id = args['order_id']
    if not isinstance(order_id, str) or not re.fullmatch(r'o-[a-zA-Z0-9]+', order_id):
        return {'error': '주문 ID를 확인해 주세요.'}
    if kit.testing:
        fixture = [{'receipt': {'orderId': 'o-test', 'unit': {'name': '테스트 상품', 'grade': 'B'}}}, {'order_id': 'o-other', 'grade': 'A'}]
        return {'order_id': order_id, 'matches': list(find_order(fixture, order_id))}
    matches = []
    for path in sorted(Path('data').rglob('*')):
        if path.suffix not in ('.json', '.jsonl') or path.is_symlink() or not path.is_file():
            continue
        try:
            for record in records(path, order_id):
                for row in find_order(record, order_id):
                    match = {'source': str(path), **row}
                    if match not in matches:
                        matches.append(match)
                    if len(matches) >= 12:
                        return {'order_id': order_id, 'matches': matches}
        except (OSError, UnicodeError, ValueError):
            continue
    return {'order_id': order_id, 'matches': matches}

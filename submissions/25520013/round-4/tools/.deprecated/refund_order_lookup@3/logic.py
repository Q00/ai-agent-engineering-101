import json
from pathlib import Path

FIELDS = ('sku', 'name', 'product', 'product_name', 'item_name', 'title', 'grade')


def find_order(node, order_id, matched=False):
    if isinstance(node, list):
        for item in node:
            yield from find_order(item, order_id, matched)
    elif isinstance(node, dict):
        matched = matched or any(node.get(key) == order_id for key in ('id', 'order_id', 'order'))
        if matched:
            row = {key: node[key] for key in FIELDS if isinstance(node.get(key), str)}
            if row:
                yield row
        for key, value in node.items():
            yield from find_order(value, order_id, key == order_id or (matched and key in ('order', 'item', 'product', 'unit', 'items')))


def run(args, kit):
    order_id = args['order_id']
    if kit.testing:
        fixture = {'orders': { 'o-test': {'item': {'product_name': '테스트 상품', 'grade': 'B'}}, 'o-other': {'product_name': '다른 상품', 'grade': 'A'}}}
        return {'order_id': order_id, 'matches': list(find_order(fixture, order_id))}
    paths = [Path('data/customer_book.json'), Path('data/forum_mentions.json'), Path('data/stock.json'), Path('data/refunds_approved.json')]
    for directory in (Path('data'), Path('data/archive')):
        for pattern in ('*order*.json', '*sale*.json', '*settle*.json', '*ledger*.json'):
            paths.extend(sorted(directory.glob(pattern)))
    matches = []
    for path in dict.fromkeys(paths):
        if not path.is_file():
            continue
        text = path.read_text(encoding='utf-8')
        if order_id not in text:
            continue
        try:
            records = json.loads(text)
        except json.JSONDecodeError:
            continue
        for row in find_order(records, order_id):
            matches.append({'source': str(path), **row})
    return {'order_id': order_id, 'matches': matches[:12]}

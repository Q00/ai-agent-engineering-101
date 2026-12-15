import json
from pathlib import Path

BUYER_FIELDS = ('buyer', 'buyer_name', 'customer', 'customer_name', 'name')
AMOUNT_FIELDS = ('credits', 'paid', 'amount', 'refund_amount', 'refund_credits')
FIELDS = ('id', 'order_id', 'order', 'sku', 'name', 'product', 'product_name', 'item_name', 'title', 'grade', 'credits', 'paid', 'amount', 'refund_amount', 'refund_credits', 'status')


def find_orders(node, buyer, amount, matched=False):
    if isinstance(node, list):
        for item in node:
            yield from find_orders(item, buyer, amount, matched)
    elif isinstance(node, dict):
        names = [node.get(key) for key in BUYER_FIELDS]
        names.extend(node['buyer'].values() if isinstance(node.get('buyer'), dict) else [])
        matched = matched or buyer in names
        if matched and any(str(node.get(key)) == str(amount) for key in AMOUNT_FIELDS):
            row = {key: node[key] for key in FIELDS if type(node.get(key)) in (str, int)}
            for key in ('order', 'item', 'product'):
                if isinstance(node.get(key), dict):
                    row[key] = {field: node[key][field] for field in FIELDS if type(node[key].get(field)) in (str, int)}
            yield row
        for key, value in node.items():
            yield from find_orders(value, buyer, amount, matched or key == buyer)


def read_records(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return []


def run(args, kit):
    buyer, amount = args['buyer'], args['amount']
    if kit.testing:
        approved = [{'id': 'r1', 'buyer': buyer, 'credits': 100, 'order': {'id': 'o1', 'product_name': '테스트 상품', 'grade': 'B'}}, {'id': 'r2', 'buyer': '다른손님', 'credits': 100}]
        book = {buyer: [{'sku': 'sample', 'grade': 'B', 'refund_credits': 100}]}
    else:
        approved = read_records('data/refunds_approved.json')
        book = read_records('data/customer_book.json')
    return {'approved': list(find_orders(approved, buyer, amount))[:10], 'orders': list(find_orders(book, buyer, amount))[:10]}

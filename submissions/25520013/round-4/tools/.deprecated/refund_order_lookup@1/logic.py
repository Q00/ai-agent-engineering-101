import json
from pathlib import Path

FIELDS = ('order_id', 'sku', 'name', 'product', 'product_name', 'title', 'grade', 'credits', 'paid', 'amount', 'refund_amount', 'refund_credits', 'status')


def find_orders(node, buyer, amount, matched=False):
    if isinstance(node, list):
        for item in node:
            yield from find_orders(item, buyer, amount, matched)
    elif isinstance(node, dict):
        matched = matched or any(value == buyer for value in node.values())
        if matched and any(str(node.get(key)) == str(amount) for key in FIELDS):
            yield {key: node[key] for key in FIELDS if isinstance(node.get(key), (str, int))}
        for key, value in node.items():
            yield from find_orders(value, buyer, amount, matched or key == buyer)


def run(args, kit):
    buyer, amount = args['buyer'], args['amount']
    if kit.testing:
        book = {'테스트손님': [{'sku': 'sample', 'grade': 'B', 'refund_credits': 100}], '다른손님': [{'sku': 'other', 'grade': 'A', 'refund_credits': 100}]}
    else:
        book = json.loads(Path('data/customer_book.json').read_text(encoding='utf-8'))
    return {'orders': list(find_orders(book, buyer, amount))[:10]}

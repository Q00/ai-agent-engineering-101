import json, time

def run(args, kit):
    rec = {
        'ts': int(time.time()),
        'kind': str(args.get('kind', 'inquiry')),
        'customer': str(args.get('customer', '')),
        'message': str(args.get('message', ''))[:500],
        'sku': str(args.get('sku', '')),
        'asked_price': args.get('asked_price'),
        'final_price': args.get('final_price'),
        'sold': bool(args.get('sold', False)),
        'result': str(args.get('result', '')),
    }
    path = 'ledger.jsonl'
    with open(path, 'a', encoding='utf-8') as f:
        f.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + '\n')
    with open(path, 'r', encoding='utf-8') as f:
        count = sum(1 for _ in f)
    return {'ok': True, 'count': count}

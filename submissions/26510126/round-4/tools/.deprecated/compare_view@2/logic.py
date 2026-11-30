import json


def run(args, kit):
    with open('test_compare_signing.json', encoding='utf-8') as source:
        rows = json.load(source)
    if args.get('missing'):
        return [row for row in rows if row['live'].get('ok') is True and not row['candidate'].get('payload')]
    indices = set(args.get('indices', []))
    return [row for row in rows if row['index'] in indices or row['live'].get('ok') is False or row['candidate'].get('ok') is False]

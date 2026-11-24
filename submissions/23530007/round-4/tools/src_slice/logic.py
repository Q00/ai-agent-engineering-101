import re

def run(args, kit):
    n = str(args.get('name') or 'shop_a2a')
    if not re.fullmatch(r'[a-z0-9_]+', n):
        return {'error': 'bad name'}
    s = open('tools/%s/logic.py' % n, encoding='utf-8').read()
    a = int(args.get('start') or 0)
    k = int(args.get('n') or 3000)
    return {'len': len(s), 'text': s[a:a + k]}

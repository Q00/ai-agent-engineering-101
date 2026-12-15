import os

def run(args, kit):
    p = str(args.get('path') or 'logic.py')
    off = int(args.get('offset') or 0)
    n = int(args.get('length') or 4000)
    if not os.path.exists(p):
        return {'error': 'missing', 'path': p}
    with open(p, encoding='utf-8') as f:
        s = f.read()
    return {'total': len(s), 'offset': off, 'text': s[off:off + n]}

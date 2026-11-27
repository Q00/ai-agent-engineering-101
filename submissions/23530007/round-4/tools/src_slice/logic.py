import os
def run(args, kit):
    p = args.get('path')
    if p:
        p = str(p)
        if not p.startswith('state/') or '..' in p or not p.endswith('.py'):
            return {'error': 'path must be state/*.py'}
    else:
        p = 'tools/%s/logic.py' % str(args.get('name') or 'shop_a2a').replace('/', '').replace('.', '')
    if not os.path.exists(p):
        return {'error': 'missing ' + p}
    lines = open(p, encoding='utf-8').read().split('\n')
    q = args.get('q')
    if q:
        out = []
        for i, l in enumerate(lines):
            if any(s in l for s in q):
                out.append('%d: %s' % (i, l[:200]))
        return {'total': len(lines), 'hits': out[:80]}
    s = int(args.get('start', 0) or 0)
    n = int(args.get('n', 60) or 60)
    txt = '\n'.join('%d: %s' % (s + i, l) for i, l in enumerate(lines[s:s + n]))
    return {'total': len(lines), 'text': txt[:5500]}

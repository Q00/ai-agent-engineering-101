import os

def _safe(p):
    p = str(p or '').strip()
    if not p or p.startswith('/') or '..' in p.replace('\\', '/').split('/'):
        return None
    return p

def run(args, kit):
    if args.get('list') is not None:
        d = _safe(args.get('list')) if args.get('list') not in ('', '.') else '.'
        if d is None:
            return {'error': 'bad path'}
        out = []
        for root, dirs, files in os.walk(d):
            for f in files:
                out.append(os.path.join(root, f))
            if len(out) > 300:
                break
        return {'files': sorted(out)[:300]}
    p = _safe(args.get('path'))
    if p is None:
        return {'error': 'bad path'}
    try:
        with open(p, encoding='utf-8', errors='replace') as f:
            t = f.read()
    except Exception as e:
        return {'error': 'cannot read: %s' % e}
    find = args.get('find')
    if isinstance(find, str) and find:
        snips, i = [], 0
        count = t.count(find)
        while len(snips) < 20:
            j = t.find(find, i)
            if j < 0:
                break
            snips.append({'at': j, 'text': t[max(0, j - 200): j + 200]})
            i = j + 1
        return {'size': len(t), 'count': count, 'snippets': snips}
    off = max(0, int(args.get('offset') or 0))
    ln = min(20000, max(1, int(args.get('length') or 6000)))
    return {'size': len(t), 'offset': off, 'text': t[off: off + ln]}

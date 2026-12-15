import os, re, json

def run(args, kit):
    pattern = args.get('pattern')
    if not pattern:
        return {'error': 'pattern required'}
    width = int(args.get('width', 160))
    maxn = int(args.get('max', 20))
    base = os.getcwd()
    paths = args.get('paths')
    targets = []
    if paths:
        for p in paths:
            if '..' in p:
                continue
            full = os.path.join(base, p)
            if os.path.isfile(full):
                targets.append(p)
    else:
        for root, dirs, files in os.walk(os.path.join(base, 'tools')):
            for f in files:
                if f in ('logic.py', 'test.py'):
                    full = os.path.join(root, f)
                    targets.append(os.path.relpath(full, base))
    try:
        rx = re.compile(pattern)
    except Exception as e:
        return {'error': 'bad regex: %s' % e}
    out = []
    total = 0
    for rel in targets:
        try:
            src = open(os.path.join(base, rel), encoding='utf-8', errors='replace').read()
        except Exception:
            continue
        for m in rx.finditer(src):
            total += 1
            if len(out) >= maxn:
                break
            s = max(0, m.start() - width)
            e = min(len(src), m.end() + width)
            out.append({'file': rel, 'line': src.count('\n', 0, m.start()) + 1, 'match': m.group(0)[:200], 'context': src[s:e]})
        if len(out) >= maxn:
            break
    return {'total_matches_scanned': total, 'returned': len(out), 'files_scanned': len(targets), 'matches': out}

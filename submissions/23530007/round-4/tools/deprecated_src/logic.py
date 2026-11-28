import os

def run(args, kit):
    base = os.path.join('tools', '.deprecated')
    q = str(args.get('q') or '')
    f = args.get('file')
    if f:
        p = os.path.normpath(os.path.join(base, str(f)))
        if not p.startswith(base) or '..' in str(f):
            return {'error': 'bad path'}
        try:
            t = open(p, encoding='utf-8').read()
        except Exception as e:
            return {'error': str(e)[:200]}
        s = int(args.get('start') or 0); n = int(args.get('n') or 5500)
        return {'len': len(t), 'text': t[s:s + n]}
    out = []
    try:
        for root, dirs, files in os.walk(base):
            for x in files:
                rel = os.path.relpath(os.path.join(root, x), base)
                if q in rel:
                    out.append(rel)
    except Exception as e:
        return {'error': str(e)[:200]}
    return {'files': sorted(out)[:80]}

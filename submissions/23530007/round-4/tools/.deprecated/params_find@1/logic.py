import json

def run(args, kit):
    q = [str(x).lower() for x in (args.get('q') or []) if str(x)]
    n = int(args.get('n') or 30)
    try:
        P = json.load(open('ops/params.json', encoding='utf-8'))
    except Exception as e:
        return {'ok': False, 'error': 'read: %s' % e}
    out = {}
    def walk(o, path):
        if len(out) >= n:
            return
        if isinstance(o, dict):
            for k, v in o.items():
                p = path + '.' + str(k) if path else str(k)
                if any(s in p.lower() for s in q):
                    if len(out) < n:
                        out[p] = json.dumps(v, ensure_ascii=False)[:600]
                else:
                    walk(v, p)
    walk(P, '')
    return {'ok': True, 'version': P.get('version'), 'n': len(out), 'hits': out}

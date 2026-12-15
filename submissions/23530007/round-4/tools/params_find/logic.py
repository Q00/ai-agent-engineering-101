import json

def run(args, kit):
    q = [str(x).lower() for x in (args.get('q') or []) if str(x)]
    n = int(args.get('n') or 30)
    leaf = bool(args.get('leaf'))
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
                isleaf = not isinstance(v, (dict, list))
                txt = json.dumps(v, ensure_ascii=False)
                hit = any(s in p.lower() for s in q) or (isleaf and any(s in txt.lower() for s in q))
                if hit and (isleaf or not leaf):
                    if len(out) < n:
                        out[p] = txt[:600]
                if not (hit and not leaf) and not isleaf:
                    walk(v, p)
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, '%s[%d]' % (path, i))
    walk(P, '')
    return {'ok': True, 'version': P.get('version'), 'n': len(out), 'hits': out}

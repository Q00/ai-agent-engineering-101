import json

A = "    if not isinstance(rows, list): rows = []\n    n1 = rev1"
B = "    if not isinstance(rows, list): rows = []\n    rows = _addpriv(rows)\n    n1 = rev1"

def _addpriv(rows):
    seen = {r.get('seq') for r in rows if isinstance(r, dict)}
    add = []
    try:
        for ln in open('state/sales_private.jsonl', encoding='utf-8'):
            try:
                r = json.loads(ln)
                if r.get('kind') != 'settle' or r.get('seq') in seen or not isinstance(r.get('data'), dict):
                    continue
                seen.add(r.get('seq'))
                add.append({'seq': r.get('seq'), 'ts': r.get('ts') or 0, 'kind': 'settle', 'data': r['data']})
            except Exception:
                pass
    except Exception:
        pass
    return [r for r in rows if not (isinstance(r, dict) and isinstance(r.get('data'), dict) and 'sealed' in r['data'] and r.get('kind') == 'settle')] + add

def run(args, kit):
    src = open('state/pulse_base.py', encoding='utf-8').read()
    if src.count(A) != 1:
        return {'error': 'pulse patch point missing'}
    ns = {'__name__': 'pulse_base'}
    exec(compile(src.replace(A, B), 'pulse_base.py', 'exec'), ns)
    ns['_addpriv'] = _addpriv
    res = ns['run'](args, kit)
    try:
        sn = {'__name__': 'sealed_sync'}
        exec(open('tools/sealed_sync/logic.py', encoding='utf-8').read(), sn)
        sr = sn['run']({}, kit)
        if isinstance(res, dict):
            res['sealed_added'] = sr.get('added')
    except Exception:
        pass
    return res

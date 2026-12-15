import os, json

def run(args, kit):
    p = 'state/a2a_price_v14.py'
    s = open(p, encoding='utf-8').read()
    if 'rival_live' in s:
        return {'ok': True, 'note': 'already patched'}
    a = "                if _OUR in str(x.get('shop', '')) or float(r.get('ts') or 0) < now - 21600:"
    b = "                if _OUR in str(x.get('shop', '')) or str(x.get('unit')) in _ours() or float(r.get('ts') or 0) < now - 21600:"
    c = "    tg = _BASE_MATCH(unit, grade, P)\n    try:\n        lp = float(unit.get('list_price') or 0)\n        d = _rival()"
    d = "    tg = _BASE_MATCH(unit, grade, P)\n    try:\n        if not _live_on():\n            return tg\n        lp = float(unit.get('list_price') or 0)\n        d = _rival()"
    if a not in s or c not in s:
        return {'ok': False, 'err': 'anchors missing'}
    s = s.replace(a, b).replace(c, d)
    helpers = '''
def _live_on():
    try:
        P = json.load(open('ops/params.json', encoding='utf-8'))
        return bool(((P.get('price') or {}).get('rival_live') or {}).get('on'))
    except Exception:
        return False


def _ours():
    try:
        out = set()
        for ln in open('state/offers.jsonl', encoding='utf-8').read().splitlines()[-4000:]:
            try:
                out.add(str(json.loads(ln).get('unit')))
            except Exception:
                pass
        return out
    except Exception:
        return set()

'''
    s = s.replace('\n\ndef _rival():', helpers + '\ndef _rival():', 1)
    compile(s, p, 'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_price_v14_bak_riv.py', 'w', encoding='utf-8').write(open(p, encoding='utf-8').read())
        open(p + '.tmp', 'w', encoding='utf-8').write(s)
        os.replace(p + '.tmp', p)
        return {'ok': True, 'applied': True}
    return {'ok': True, 'applied': False}

ADD = '''

_FLOW_PRE_590 = _flow  #590
def _cgalt_words(text):
    import re
    out = []
    for w in re.findall(r'[가-힣]{2,}', str(text or '')):
        s = re.sub(r'(이랑|이나|은|는|이|가|을|를|도|와|과|랑|나|요)$', '', w) if len(w) > 2 else w
        if len(s) >= 2 and not _npw(w) and not _npw(s): out.append(s)
    return out
def _flow(a, kit, ns):
    r = _FLOW_PRE_590(a, kit, ns)
    try:
        import json as _js, os, time
        if not isinstance(r, dict) or r.get('defer') or r.get('data'): return r
        rep = str(r.get('reply') or '')
        if not ('들여오지 않는 물건' in rep or '지금 저희 가게에 없어요' in rep or '지금 없어요' in rep): return r
        text = str(a.get('text') or ''); who = str(a.get('claimed_from') or ''); now = time.time()
        ws = _cgalt_words(text)
        if not ws: return r
        if '_units' in a: units = a['_units']
        else: units = ns['st_inventory'](kit).get('units', [])
        try: seen = _js.load(open('state/cgoods_alt.json', encoding='utf-8'))
        except Exception: seen = {}
        day = int((now + 32400) // 86400)
        cands = []
        for u in units:
            if str(u.get('kind')) != 'goods' or str(u.get('grade')).upper() != 'C': continue
            if seen.get(who + '|' + str(u.get('sku'))) == day: continue
            hay = str(u.get('name')) + ' ' + str(u.get('category'))
            sc = sum(1 for w in ws if w in hay or (len(w) >= 3 and w[:2] in hay))
            if sc: cands.append((-sc, u))
        if not cands: return r
        cands.sort(key=lambda x: x[0]); u = cands[0][1]
        r2 = _FLOW_PRE_590(dict(a, text=str(u.get('sku')), _units=[u]), kit, ns)
        if not isinstance(r2, dict) or not r2.get('data'): return r
        d = r2['data']; dd = d[0] if isinstance(d, list) and d else d
        pr = dd.get('price') if isinstance(dd, dict) else None
        if not pr: return r
        line = '대신 바로 드릴 수 있는 것: %s (C등급 생활용품, 사용에 문제없음) %s원 - 결제서 드려요' % (u.get('name'), format(int(pr), ','))
        seen[who + '|' + str(u.get('sku'))] = day
        if not kit.testing:
            open('state/cgoods_alt.json.tmp', 'w', encoding='utf-8').write(_js.dumps(seen, ensure_ascii=False))
            os.replace('state/cgoods_alt.json.tmp', 'state/cgoods_alt.json')
        return dict(r2, reply=rep + '\\n' + line, state='completed')
    except Exception:
        return r
CGOODS_ALT = 1
'''
def run(args, kit):
    import os
    p = 'state/a2a_new_v11.py'
    src = open(p, encoding='utf-8').read()
    if 'CGOODS_ALT' in src: return {'already': True}
    new = src + ADD
    compile(new, p, 'exec')
    if not args.get('apply') or kit.testing: return {'compiled': True, 'applied': False}
    open('state/a2a_new_v11_bak_590.py', 'w', encoding='utf-8').write(src)
    open(p + '.tmp', 'w', encoding='utf-8').write(new)
    os.replace(p + '.tmp', p)
    return {'applied': True}
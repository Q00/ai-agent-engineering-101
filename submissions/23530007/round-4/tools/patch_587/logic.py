import os, re
def run(args, kit):
    p = 'state/a2a_new_v11.py'
    s = open(p, encoding='utf-8').read()
    if 'NC_REPEAT' in s:
        return {'ok': True, 'note': 'already'}
    H = r'''def _nc_load():
    try: return json.load(open('state/nc_said.json', encoding='utf-8'))
    except Exception: return {}
def _nc_seen(w):  #NC_REPEAT
    who = str(globals().get('_WHO') or '')
    try: return bool(who) and time.time() - float((_nc_load().get(who) or {}).get(w, 0)) < 3600
    except Exception: return False
def _nc_rec(ws):  #NC_REPEAT
    who = str(globals().get('_WHO') or '')
    if not who or re.match(r'(시뮬|추적|말투)', who): return
    try:
        import os
        now = time.time(); d = _nc_load()
        d = {k: {w: t for w, t in v.items() if now - float(t) < 3600} for k, v in d.items() if isinstance(v, dict)}
        d.setdefault(who, {})
        for w in ws: d[who][w] = now
        json.dump(d, open('state/nc_said.tmp', 'w', encoding='utf-8'), ensure_ascii=False)
        os.replace('state/nc_said.tmp', 'state/nc_said.json')
    except Exception: pass

'''
    a1 = "def _mline(miss, mins):\n"
    a2 = "    if not ok: return ''\n    _j = ok[:4][-1] if ok else ''\n"
    b2 = "    if not ok: return ''\n    ok = [w for w in ok if not _nc_seen(w)]  #NC_REPEAT\n    if not ok: return '죄송해요, 말씀하신 물건들은 지금 저희 가게에 없어요.'\n    _j = ok[:4][-1] if ok else ''\n"
    a3 = "    return _prom(ok[:4]) or ('죄송해요, ' + '·'.join(ok[:4]) + _p + ' 저희가 들여오지 않는 물건이에요.')\n"
    b3 = "    _pr = _prom(ok[:4])\n    if _pr and '들여오지' not in _pr: return _pr\n    _nc_rec(ok[:4])\n    return _pr or ('죄송해요, ' + '·'.join(ok[:4]) + _p + ' 저희가 들여오지 않는 물건이에요.')\n"
    a4 = "                line = _prom([wd]) or ('죄송해요, %s는 저희가 들여오지 않는 물건이에요.' % wd)\n"
    b4 = ("                _cw = [wd] if not _nc_seen(wd) else [w2 for w2 in [re.sub(r'(은요|는요|은|는|이|가|을|를|도|이나|나)$', '', x) for x in re.findall(r'[가-힣]{2,}', text)] if len(w2) >= 2 and not _nc_seen(w2) and not _npw(w2) and not re.match(r'(있|없|혹시|주세|찾|알결|괜찮|그럼|그리고|저희|제가|우리|아까)', w2)][:1]  #NC_REPEAT\n"
          "                line = (_prom(_cw) or ('죄송해요, %s는 저희가 들여오지 않는 물건이에요.' % _cw[0])) if _cw else '죄송해요, 말씀하신 물건들은 지금 저희 가게에 없어요.'\n"
          "                if _cw: _nc_rec(_cw)\n")
    for a in (a1, a2, a3, a4):
        if s.count(a) != 1:
            return {'ok': False, 'err': 'anchor', 'a': a[:40], 'n': s.count(a)}
    n = s.replace(a1, H + a1).replace(a2, b2).replace(a3, b3).replace(a4, b4)
    try:
        compile(n, p, 'exec')
    except Exception as e:
        return {'ok': False, 'err': 'compile %s' % e}
    if kit.testing or not args.get('apply'):
        return {'ok': True, 'dry': True, 'len': len(n)}
    open('state/a2a_new_v11_bak_587.py', 'w', encoding='utf-8').write(s)
    open('state/a2a_new_v11.tmp', 'w', encoding='utf-8').write(n)
    os.replace('state/a2a_new_v11.tmp', p)
    return {'ok': True, 'applied': True}

def run(args, kit):
    p = 'state/a2a_new_v11.py'
    s = open(p, encoding='utf-8').read()
    if '_wait2' in s:
        return {'ok': True, 'note': 'already'}
    old = "        w = hit[0]\n        p = '은' if 0xAC00"
    if s.count(old) != 1:
        return {'ok': False, 'err': 'anchor'}
    new = ("        w = hit[0]\n"
           "        try:\n"
           "            _wait2 = 1\n"
           "            import httpx as _hx\n"
           "            _cat = {c.get('sku'): c for c in _hx.get('https://market.ourolabs.ai/api/catalog', timeout=2.5).json()}\n"
           "            _c = _cat.get(sku) or {}\n"
           "            _sk = json.load(open('state/promises.json', encoding='utf-8')).get('skus') or []\n"
           "            if (_c.get('kind') != 'food' or float(_c.get('list_price') or 0) > 15000) and sku not in _sk:\n"
           "                _pp = '은' if 0xAC00 <= ord(w[-1]) <= 0xD7A3 and (ord(w[-1]) - 0xAC00) % 28 else '는'\n"
           "                return '죄송해요, %s%s 지금 없어요. 자주 찾는 물건이 아니라 바로 들여오기는 어려워요.' % (w, _pp)\n"
           "        except Exception:\n"
           "            pass\n"
           "        p = '은' if 0xAC00")
    n = s.replace(old, new)
    compile(n, p, 'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak_wait2.py', 'w', encoding='utf-8').write(s)
        open(p, 'w', encoding='utf-8').write(n)
        return {'ok': True, 'applied': True}
    return {'ok': True, 'applied': False}
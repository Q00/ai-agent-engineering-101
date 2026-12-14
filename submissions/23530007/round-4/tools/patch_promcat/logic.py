def run(args, kit):
    p = 'state/a2a_new_v11.py'
    s = open(p, encoding='utf-8').read()
    old = "        if not hit: return ''\n        n = 23\n"
    if old not in s:
        return {'ok': False, 'why': 'anchor missing or already patched'}
    new = ("        if not hit:\n"
           "            try:\n"
           "                cat = httpx.get('https://market.ourolabs.ai/api/catalog', timeout=2.5).json()\n"
           "                cand = {}\n"
           "                for w in ws:\n"
           "                    w = str(w)\n"
           "                    if len(w) < 2: continue\n"
           "                    for c in cat:\n"
           "                        if w in str(c.get('name')): cand.setdefault(c.get('sku'), (w, c))\n"
           "                if cand:\n"
           "                    cnt = {}\n"
           "                    try:\n"
           "                        lg = httpx.get('https://market.ourolabs.ai/api/ledger?after=-500', timeout=2.5).json()\n"
           "                        for x in lg:\n"
           "                            d = x.get('data') or {}\n"
           "                            if x.get('kind') == 'settle' and d.get('sku') in cand: cnt[d.get('sku')] = cnt.get(d.get('sku'), 0) + 1\n"
           "                    except Exception: pass\n"
           "                    b = max(cand, key=lambda k: cnt.get(k, 0))\n"
           "                    hit = (cand[b][0], {'sku': b, 'name': cand[b][1].get('name')})\n"
           "            except Exception: hit = None\n"
           "        if not hit: return ''\n        n = 23\n")
    s2 = s.replace(old, new, 1)
    compile(s2, p, 'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak_promcat.py', 'w', encoding='utf-8').write(s)
        open(p + '.tmp', 'w', encoding='utf-8').write(s2)
        import os
        os.replace(p + '.tmp', p)
    return {'ok': True, 'applied': bool(args.get('apply') and not kit.testing)}
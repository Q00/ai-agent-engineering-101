FN = '''
def _ff_apply(r, args, kit):
    # FEELFIX38015
    who = str(args.get('claimed_from') or '') if isinstance(args, dict) else ''
    if not who or not isinstance(r, dict) or r.get('defer'):
        return r
    rep = str(r.get('reply') or '')
    d = r.get('data')
    if not rep or (isinstance(d, dict) and d.get('checkout_jwt')):
        return r
    now = time.time()
    try:
        m = json.load(open('state/ff_last.json', encoding='utf-8'))
        if not isinstance(m, dict):
            m = {}
    except Exception:
        m = {}
    key = rep.strip()[:80]
    p = m.get(who)
    out = r
    if isinstance(p, list) and len(p) == 2 and now - float(p[0]) < 1800 and p[1] == key:
        out = {'reply': '말씀하신 물건은 지금 저희 가게에 없어요. 필요한 다른 물건을 말씀해 주세요.', 'state': 'input_required'}
        key = out['reply'][:80]
    m[who] = [now, key]
    m = dict(sorted(m.items(), key=lambda kv: -float(kv[1][0]))[:300])
    if not kit.testing:
        try:
            import os
            open('state/ff_last.tmp', 'w', encoding='utf-8').write(json.dumps(m, ensure_ascii=False))
            os.replace('state/ff_last.tmp', 'state/ff_last.json')
        except Exception:
            pass
    return out

'''
OLD = "def run(args, kit):\n    if isinstance(args, dict) and '_memt' in args:"
OLD2 = "    r = run0(args, kit)\n    try:\n        who = str(args.get('claimed_from')"
NEW2 = "    r = run0(args, kit)\n    try:\n        r = _ff_apply(r, args, kit)\n    except Exception:\n        pass\n    try:\n        who = str(args.get('claimed_from')"

def run(args, kit):
    src = open('state/shop_a2a_v50.py', encoding='utf-8').read()
    if 'FEELFIX38015' in src:
        return {'status': 'already'}
    if src.count(OLD) != 1 or src.count(OLD2) != 1:
        return {'error': 'anchor'}
    new = src.replace(OLD, FN + OLD).replace(OLD2, NEW2)
    compile(new, 'v50', 'exec')
    if not args.get('apply') or kit.testing:
        return {'status': 'ok-dry', 'len': len(new)}
    open('state/shop_a2a_v50_bak_594.py', 'w', encoding='utf-8').write(src)
    open('state/shop_a2a_v50.tmp', 'w', encoding='utf-8').write(new)
    import os
    os.replace('state/shop_a2a_v50.tmp', 'state/shop_a2a_v50.py')
    return {'status': 'applied'}
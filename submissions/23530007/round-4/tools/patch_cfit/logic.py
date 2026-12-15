W = '''

_FLOW_PRE_CFIT = _flow
def _flow(a, kit, ns):
    r = _FLOW_PRE_CFIT(a, kit, ns)
    try:
        if not isinstance(r, dict) or r.get('defer') or not r.get('data'): return r
        text = str(a.get('text') or ''); who = str(a.get('claimed_from') or ''); now = time.time()
        if NOC.search(text) or CLR406_CF.search(text) or '떨이' in text: return r
        try: cf = json.load(open('state/reply_dict.json', encoding='utf-8')).get('c_fit') or {}
        except Exception: cf = {}
        fm = cf.get(who)
        if not isinstance(fm, (int, float)): return r
        if '_units' in a: raw = a['_units']
        else:
            inv = ns['st_inventory'](kit); raw = list(inv.get('units', [])) + list(inv.get('stale_c', []) or [])
        best = None
        for u in raw:
            if str(u.get('grade')).upper() != 'C' or not _hit(u, text): continue
            e = _t(u.get('expires_at')); s = _t(u.get('supplied_at'))
            if not e or not s or e <= s: continue
            ratio = (e - now) / (e - s)
            if ratio >= fm and e - now > 3 * 3600 and (best is None or ratio > best[0]): best = (ratio, u, e)
        if not best: return r
        u = best[1]
        try: P = json.load(open('ops/params.json', encoding='utf-8'))
        except Exception: P = {}
        q = ns['pr_quote'](u, {}, 0, P, now)
        p = int(q.get('price') or 0)
        if p <= 0: return r
        r['reply'] = str(r.get('reply') or '') + '\\n(떨이) %s (SKU %s) C등급 %d원, 기한 %d시간 남음. 원하시면 "떨이"라고 해 주세요.' % (str(u.get('name'))[:20], u.get('sku'), p, int((best[2] - now) / 3600))
    except Exception:
        pass
    return r
CLR406_CF = re.compile(r'마감|떨이|처분|싸게|싼\\\\s*것|싼\\\\s*거|제일\\\\s*싼|저렴한')
'''
def run(args, kit):
    p = 'state/a2a_new_v11.py'
    src = open(p, encoding='utf-8').read()
    if '_FLOW_PRE_CFIT' in src: return {'ok': False, 'why': 'already'}
    new = src.rstrip('\n') + '\n' + W
    compile(new, p, 'exec')
    if args.get('apply') and not kit.testing:
        open('state/a2a_new_v11_bak_cfit.py', 'w', encoding='utf-8').write(src)
        open(p + '.tmp', 'w', encoding='utf-8').write(new)
        import os; os.replace(p + '.tmp', p)
    return {'ok': True, 'len': len(new), 'applied': bool(args.get('apply')) and not kit.testing}
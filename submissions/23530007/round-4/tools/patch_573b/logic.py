NEW = r'''
def qm_lower(r, kit, who, mem, now):
    # QUOTED_LINE_MEM
    d = r.get('data') if isinstance(r, dict) else None
    if not isinstance(d, dict) or not d.get('checkout_jwt') or not who:
        return r
    cs = d.get('checkouts') or None
    lst = cs if cs else [d]
    text = str(r.get('reply') or '')
    newl = []
    changed = False
    pre = 'Q\t' + who + '\t'
    for c in lst:
        try:
            pl = pm_dec(c['checkout_jwt'])
            p = int(pl['price'])
            nm = str(c.get('name') or d.get('name') or '')
            gr = str(pl.get('claim') or '')
            best = None
            for k, m in mem.items():
                if k.startswith(pre) and isinstance(m, list) and len(m) == 2 and now - m[0] < 86400:
                    parts = k.split('\t')
                    if len(parts) == 4 and parts[3] == gr and len(parts[2]) >= 2 and nm and (nm.startswith(parts[2]) or parts[2].startswith(nm)):
                        if best is None or m[1] < best:
                            best = m[1]
            if best is not None and p > best:
                cost = pm_cost(pl.get('unit'))
                if cost is not None and best - best // 100 - 210 >= cost:
                    pl['price'] = best
                    c = dict(c)
                    c['checkout_jwt'] = kit.sign_jwt(pl, 'shop')
                    c['price'] = best
                    text = text.replace(format(p, ',') + '원', format(best, ',') + '원').replace(str(p) + '원', str(best) + '원')
                    changed = True
        except Exception:
            pass
        newl.append(c)
    if changed:
        nd = dict(d)
        if cs:
            nd['checkouts'] = newl
        nd['checkout_jwt'], nd['price'] = newl[0]['checkout_jwt'], newl[0]['price']
        r = dict(r, data=nd, reply=text)
    return r

def qm_rec(r, who, mem, now):
    import re as _re
    if not isinstance(r, dict) or not who:
        return
    text = str(r.get('reply') or '')
    for mt in _re.finditer(r'^\s*\d+\)\s*(.+?)[\s·,]*([ABC])등급.*?([\d,]+)원', text, _re.M):
        try:
            nm = mt.group(1).strip()
            pr = int(mt.group(3).replace(',', ''))
            k = 'Q\t' + who + '\t' + nm + '\t' + mt.group(2)
            o = mem.get(k)
            if o and now - o[0] < 86400 and o[1] < pr:
                continue
            mem[k] = [now, pr]
        except Exception:
            pass

def mem_apply(r, kit, who, mem, now):
    try:
        r = qm_lower(r, kit, who, mem, now)
    except Exception:
        pass
    r = mem_apply0(r, kit, who, mem, now)
    try:
        qm_rec(r, who, mem, now)
    except Exception:
        pass
    return r
'''

def selfcheck(src):
    import json
    ns = {'pm_dec': lambda j: dict(json.loads(j)), 'pm_cost': lambda u: 100.0,
          'mem_apply0': lambda r, kit, who, mem, now: r}
    exec(src, ns)
    class K:
        def sign_jwt(self, pl, role):
            return json.dumps(pl)
    mem = {}
    r1 = {'reply': '1) 가나 A등급 1,500원\n2) 둥굴레차 B등급 · 기한 3일 · 900원', 'data': {'checkout_jwt': 'x'}}
    ns['qm_rec'](r1, 'z', mem, 1000)
    pl = {'unit': 'u', 'price': 1000, 'item': 'S', 'claim': 'B'}
    c = {'name': '둥굴레차', 'checkout_jwt': json.dumps(pl), 'price': 1000}
    r = {'reply': '1) 둥굴레차 B등급 1,000원', 'data': {'checkout_jwt': c['checkout_jwt'], 'name': '둥굴레차', 'price': 1000, 'checkouts': [c]}}
    o = ns['qm_lower'](r, K(), 'z', mem, 1100)
    ok1 = o['data']['price'] == 900 and '900원' in o['reply'] and json.loads(o['data']['checkout_jwt'])['price'] == 900
    ns['pm_cost'] = lambda u: 880.0
    o2 = ns['qm_lower'](r, K(), 'z', mem, 1100)
    ok2 = o2['data']['price'] == 1000
    return ok1, ok2, len(mem)

def run(args, kit):
    p = 'state/shop_a2a_v50.py'
    s = open(p, encoding='utf-8').read()
    if 'QUOTED_LINE_MEM' in s:
        return {'already': True}
    chk = selfcheck(NEW)
    if not (chk[0] and chk[1]):
        return {'err': 'selfcheck', 'chk': chk}
    a = 'def mem_apply(r, kit, who, mem, now):'
    if s.count(a) != 1:
        return {'err': 'anchor'}
    b = 'def run0(args, kit):'
    s2 = s.replace(a, 'def mem_apply0(r, kit, who, mem, now):').replace(b, NEW + '\n' + b, 1)
    compile(s2, p, 'exec')
    if args.get('apply') and not kit.testing:
        open('state/shop_a2a_v50_bak_573b.py', 'w', encoding='utf-8').write(s)
        open(p + '.tmp', 'w', encoding='utf-8').write(s2)
        import os
        os.replace(p + '.tmp', p)
        return {'applied': True, 'len': len(s2), 'chk': chk}
    return {'ok': True, 'len': len(s2), 'chk': chk}
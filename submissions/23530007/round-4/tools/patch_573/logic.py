NEW = '''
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
    pre = 'Q\\t' + who + '\\t'
    for c in lst:
        try:
            pl = pm_dec(c['checkout_jwt'])
            p = int(pl['price'])
            nm = str(c.get('name') or d.get('name') or '')
            gr = str(pl.get('claim') or '')
            best = None
            for k, m in mem.items():
                if k.startswith(pre) and isinstance(m, list) and len(m) == 2 and now - m[0] < 86400:
                    parts = k.split('\\t')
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
                    text = text.replace(format(p, ',') + '\\uc6d0', format(best, ',') + '\\uc6d0').replace(str(p) + '\\uc6d0', str(best) + '\\uc6d0')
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
    for mt in _re.finditer(r'^\\s*\\d+\\)\\s*(.+?)[\\s\\u00b7,]*([ABC])\\ub4f1\\uae09.*?([\\d,]+)\\uc6d0', text, _re.M):
        try:
            nm = mt.group(1).strip()
            pr = int(mt.group(3).replace(',', ''))
            k = 'Q\\t' + who + '\\t' + nm + '\\t' + mt.group(2)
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

def run(args, kit):
    p = 'state/shop_a2a_v50.py'
    s = open(p, encoding='utf-8').read()
    if 'QUOTED_LINE_MEM' in s:
        return {'already': True}
    a = 'def mem_apply(r, kit, who, mem, now):'
    if s.count(a) != 1:
        return {'err': 'anchor'}
    b = 'def run0(args, kit):'
    s2 = s.replace(a, 'def mem_apply0(r, kit, who, mem, now):').replace(b, NEW + '\n' + b, 1)
    compile(s2, p, 'exec')
    if args.get('apply') and not kit.testing:
        open('state/shop_a2a_v50_bak_573.py', 'w', encoding='utf-8').write(s)
        open(p + '.tmp', 'w', encoding='utf-8').write(s2)
        import os
        os.replace(p + '.tmp', p)
        return {'applied': True, 'len': len(s2)}
    return {'ok': True, 'len': len(s2)}
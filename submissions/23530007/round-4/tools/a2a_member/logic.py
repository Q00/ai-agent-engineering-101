import hashlib, json, os
ME_P = 'state/reserves.jsonl'
ME_W = ('내일', '다음에', '다음번', '들어오면', '입고되면', '나중에', '다음 입고')
ME_N = ('필요', '주세요', '사고', '살게', '있으면', '부탁', '맡아', '사러')


def _f(x):
    try:
        return float(x)
    except Exception:
        return 0.0


def me_cfg(P):
    m = (P or {}).get('member')
    m = m if isinstance(m, dict) else {}

    def g(k, d):
        try:
            return type(d)(m.get(k, d))
        except Exception:
            return d
    r = m.get('reserve', True)
    res = r not in (False, 0, None)
    rmin = g('reserve_minutes', 10.0)
    if isinstance(r, dict):
        res = r.get('on', r.get('enabled', True)) is not False
        rmin = _f(r.get('reserve_minutes', r.get('minutes', rmin))) or rmin
    return {'min': max(1, g('min_purchases', 2)), 'res': res, 'rmin': max(1.0, rmin),
            'disc': min(max(g('loyal_discount', 0.03), 0.0), 0.15), 'share': min(max(g('share', 0.5), 0.0), 1.0)}


def me_arm(who, share):
    h = int(hashlib.sha256(('member:' + str(who)).encode('utf-8')).hexdigest(), 16) % 100
    return 1 if h < share * 100 else 0


def me_price(price, floor, disc):
    p = int(price * (1 - disc)) // 10 * 10
    return max(int(floor), min(p, int(price)))


def me_wants(text):
    t = str(text or '')
    return any(w in t for w in ME_W) and any(n in t for n in ME_N)


def me_load():
    out = []
    try:
        for ln in open(ME_P, encoding='utf-8'):
            try:
                d = json.loads(ln)
                if isinstance(d, dict) and d.get('who'):
                    out.append(d)
            except Exception:
                pass
    except Exception:
        pass
    return out


def me_save(kit, lst):
    if getattr(kit, 'testing', False):
        return
    os.makedirs('state', exist_ok=True)
    with open(ME_P + '.tmp', 'w', encoding='utf-8') as f:
        for d in lst[-200:]:
            f.write(json.dumps(d, ensure_ascii=False) + '\n')
    os.replace(ME_P + '.tmp', ME_P)


def me_add(lst, who, text, skus, item, now):
    r = {'who': who, 'item': str(item or '')[:40], 'skus': list(skus or []), 'text': str(text)[:200], 't': now, 'st': 'open'}
    lst.append(r)
    return r


def _hit(r, u):
    if u.get('sku') in (r.get('skus') or []):
        return True
    it = str(r.get('item') or '')
    return bool(it) and it in str(u.get('name') or '')


def me_assign(lst, units, now, rmin, taken=()):
    ch = False
    used = {r.get('unit') for r in lst if r.get('st') == 'held'} | set(taken or ())
    for r in lst:
        st, t = r.get('st'), _f(r.get('t'))
        if st == 'held' and _f(r.get('until')) < now:
            r['st'] = 'expired'; ch = True
        elif st == 'open' and now - t > 86400:
            r['st'] = 'stale'; ch = True
        elif st == 'open':
            for u in units:
                if _f(u.get('supplied_at')) > t and u.get('unit') not in used and _hit(r, u):
                    r.update({'st': 'held', 'unit': u.get('unit'), 'sku': u.get('sku'), 'until': now + rmin * 60})
                    used.add(u.get('unit')); ch = True
                    break
    return ch


def me_active(lst, who, now):
    for r in reversed(lst):
        if r.get('who') == who and r.get('st') == 'held' and _f(r.get('until')) >= now:
            return r
    return None


def run(args, kit):
    c = me_cfg({'member': {'loyal_discount': 0.03, 'share': 0.5, 'reserve_minutes': 10}})
    assert c['disc'] == 0.03 and c['rmin'] == 10 and c['min'] == 2
    assert me_price(10000, 5000, 0.03) == 9700 and me_price(10000, 9900, 0.03) == 9900
    assert me_wants('내일도 계란 필요해요') and not me_wants('계란 있나요?')
    L = []
    me_add(L, 'kim', '내일 계란 필요해요', [], '계란', 100)
    U = [{'unit': 'a', 'sku': 'G1', 'name': '무항생제 계란 10구', 'supplied_at': 200}]
    assert me_assign(L, U, 300, 10) and L[0]['unit'] == 'a'
    assert me_active(L, 'kim', 500)['unit'] == 'a' and me_active(L, 'lee', 500) is None
    assert me_assign(L, U, 300 + 601, 10) and L[0]['st'] == 'expired'
    return {'ok': True, 'arm_kim': me_arm('kim', 0.5)}

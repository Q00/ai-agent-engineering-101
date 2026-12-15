import json, time, re
FO_P = 'state/forum_last.json'
FO_FEAT = [['Gab7c8b3d', '계란 20구'], ['G02f9f99c', '총각김치'], ['G5c96ee78', '실큰두부'], ['Gdd41552f', '콩나물']]
FO_HEAD = 'yms979 동네 식품가게: '
FO_TAIL = ' — yms979에 품목만 말씀하시면 1초 안에 주문서'


def _fnum(x, d):
    try:
        return float(x)
    except Exception:
        return d


def fo_name(s, n=14):
    s = re.sub(r'\[[^\]]*\]|【[^】]*】', ' ', str(s or ''))
    h = re.split(r'[/|,]', s)[0]
    if len(h.strip()) >= 3:
        s = h
    ws = re.sub(r'\s+', ' ', s).strip().split(' ')
    out = ''
    for w in ws:
        c = (out + ' ' + w).strip()
        if len(c) > n:
            break
        out = c
    return (out or (ws[0][:n] if ws else '')).strip(' -·/,(')


def fo_good(units, shelf, P, now):
    best = {}
    for u in units:
        try:
            q = dict(pr_quote(u, shelf, 0, P, now))
        except Exception:
            continue
        q['grade'] = q.get('grade') or u.get('grade')
        if q['grade'] not in ('A', 'B') or q.get('cheap'):
            continue
        if u.get('kind') != 'goods':
            sh = _fnum(shelf.get(u.get('sku')), 720)
            if _fnum(q.get('left_h'), 0) < min(24, sh * 0.5):
                continue
        s = u.get('sku')
        if s not in best or q['grade'] < best[s][1]['grade']:
            best[s] = (u, q)
    return list(best.values())


def fo_feat(P):
    f = (P.get('forum') or {}).get('feature') if isinstance(P.get('forum'), dict) else None
    try:
        f = [[str(a), str(b)] for a, b in f] if f else None
    except Exception:
        f = None
    return f or FO_FEAT


def fo_build(good, k, req=None, P=None):
    feat = fo_feat(P or {})
    by = {x[0].get('sku'): x for x in good}
    sel = [(lab, by[s]) for s, lab in feat if s in by]
    if sel:
        r = k % len(sel)
        sel = sel[r:] + sel[:r]
    fs = {s for s, _ in feat}
    rest = [x for x in good if x[0].get('sku') not in fs and _fnum(x[0].get('list_price'), 1e9) <= 20000]
    rest.sort(key=lambda x: (x[0].get('sku') not in (req or set()), x[1]['grade'], _fnum(x[1].get('price'), 0)))
    parts = []
    for lab, (u, q) in sel:
        parts.append('%s(SKU %s) %s등급 %s원' % (lab, u.get('sku'), q['grade'], format(int(q['price']), ',')))
    for u, q in rest[:6]:
        parts.append('%s %s등급 %s원' % (fo_name(u.get('name', '')), q['grade'], format(int(q['price']), ',')))
    out = []
    for s in parts:
        if len(FO_HEAD + ', '.join(out + [s]) + FO_TAIL) <= 238:
            out.append(s)
    if not out:
        return None
    return FO_HEAD + ', '.join(out) + FO_TAIL


def fo_reqskus(now):
    out = set()
    try:
        lines = open('state/requests.jsonl', encoding='utf-8').read().splitlines()[-300:]
    except Exception:
        return out
    for ln in lines:
        try:
            r = json.loads(ln)
            if now - _fnum(r.get('t'), 0) < 6 * 3600:
                out |= {s for s in (r.get('skus') or []) if isinstance(s, str)}
        except Exception:
            continue
    return out


def fo_tick(kit, units=None, force=False, tmo=1.0):
    import httpx
    if getattr(kit, 'testing', False) and not force:
        return {'skipped': 'test'}
    P = st_params()
    now = time.time()
    st = st_load(FO_P, {})
    st = st if isinstance(st, dict) else {}
    if not force and (now - _fnum(st.get('t'), 0) < 300 or now - _fnum(st.get('try'), 0) < 45):
        return {'skipped': 'wait'}
    st['try'] = now
    st_save(kit, FO_P, st)
    if units is None:
        units = (st_load(P_INV, {}).get('inv') or {}).get('units') or []
    shelf = st_load(P_SHELF, {}).get('m') or {}
    good = fo_good(units, shelf, P, now)
    rep = st.get('r') if isinstance(st.get('r'), list) else []
    k = int(_fnum(st.get('k'), 0))
    body = None
    try:
        ps = httpx.get(kit.market + '/api/forum', params={'limit': 30}, timeout=tmo).json()
        ps = ps.get('posts', []) if isinstance(ps, dict) else ps
        for p in ps:
            if p.get('role') != 'buyer' or p.get('id') in rep:
                continue
            f = m_find(str(p.get('text', '')), {}, [x[0] for x in good])
            if f.get('units') and not f.get('similar'):
                u = f['units'][0]
                q = pr_quote(u, shelf, 0, P, now)
                body = {'thread': p.get('thread') or p['id'], 'text': '찾으시는 것 yms979에 있습니다: %s (SKU %s) %s등급 %s원. yms979에 품목만 말씀하시면 1초 안에 주문서를 드립니다.' % (fo_name(u.get('name', ''), 30), u.get('sku'), q.get('grade') or u.get('grade'), format(int(q['price']), ','))}
                rep = (rep + [p.get('id')])[-50:]
                break
    except Exception:
        pass
    if body is None:
        t = fo_build(good, k, fo_reqskus(now), P)
        if not t:
            return {'skipped': 'no items'}
        body = {'text': t}
    try:
        r = httpx.post(kit.market + '/api/forum', json=body, timeout=max(tmo, 3.0),
                       headers={'authorization': 'Bearer ' + kit.token('shop')})
        sc = r.status_code
    except Exception as e:
        return {'error': str(e)[:120]}
    if sc == 429:
        st['try'] = now + 15
        st_save(kit, FO_P, st)
        return {'skipped': '429'}
    if sc >= 300:
        return {'error': sc, 'body': r.text[:200]}
    st.update({'t': now, 'k': k + (0 if 'thread' in body else 1), 'r': rep})
    st_save(kit, FO_P, st)
    return {'posted': body['text'][:240], 'thread': body.get('thread')}


def run(args, kit):
    g = globals()
    if 'st_params' not in g:
        for n in ('a2a_state', 'a2a_price', 'a2a_match'):
            exec(open('tools/%s/logic.py' % n, encoding='utf-8').read(), g)
    if (args or {}).get('op') == 'post':
        return fo_tick(kit, force=True, tmo=5.0)
    us = [({'sku': 'Gab7c8b3d', 'name': '한계란 20구', 'list_price': 9000}, {'grade': 'A', 'price': 6900}),
          ({'sku': 'G9', 'name': '[x] 계란 40구 대란', 'list_price': 25000}, {'grade': 'A', 'price': 19000}),
          ({'sku': 'Gdd41552f', 'name': '콩나물', 'list_price': 2500}, {'grade': 'B', 'price': 1900})]
    t = fo_build(us, 1, set(), {})
    assert t.startswith('yms979 동네 식품가게:') and '1위' not in t and 'SKU Gab7c8b3d' in t and '6,900원' in t and '40구' not in t and len(t) <= 240, t
    assert fo_tick(kit) == {'skipped': 'test'} if kit.testing else True
    return {'ok': True, 'sample': t}
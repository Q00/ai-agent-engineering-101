import json, time, re
FO_P = 'state/forum_last.json'
FO_MEALS = [('찌개거리', ['두부', '김치', '애호박', '양파', '감자', '돼지', '버섯', '대파', '고추']),
            ('비빔밥 재료', ['콩나물', '시금치', '계란', '쌀', '고추장', '당근', '참기름', '상추']),
            ('아침거리', ['계란', '우유', '두유', '빵', '요거트', '사과', '바나나', '시리얼'])]
FO_CATS = [('쌀·잡곡', ['쌀', '잡곡', '현미', '보리']), ('김치·반찬', ['김치', '반찬', '젓갈', '김 ']),
           ('과일', ['과일', '사과', '감귤', '귤', '바나나', '딸기', '포도']), ('생선·고기', ['생선', '고기', '고등어', '가자미', '돼지', '닭', '오징어', '정육'])]
FO_TAIL = ' — yms979에 품목만 말씀하시면 1초 안에 주문서'


def _fnum(x, d):
    try:
        return float(x)
    except Exception:
        return d


def _ts(x):
    v = _fnum(x, None)
    if v is not None:
        return v
    try:
        from datetime import datetime
        return datetime.fromisoformat(str(x).replace('Z', '+00:00')).timestamp()
    except Exception:
        return 0.0


def fo_name(s, n=18):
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
    if not out:
        out = ws[0][:n] if ws else ''
    return out.strip(' -·/,(')


def _gr(u, q):
    return q.get('grade') or u.get('grade')


def fo_good(units, shelf, P, now):
    out, seen = [], set()
    for u in units:
        try:
            q = dict(pr_quote(u, shelf, 0, P, now))
        except Exception:
            continue
        q['grade'] = _gr(u, q)
        if q['grade'] not in ('A', 'B') or q.get('cheap') or u.get('sku') in seen:
            continue
        if not q.get('goods') and u.get('kind') != 'goods':
            sh = _fnum(shelf.get(u.get('sku')), 720)
            if _fnum(q.get('left_h'), 0) < min(24, sh * 0.5):
                continue
        seen.add(u.get('sku'))
        out.append((u, q))
    return out


def _has(u, ws):
    s = str(u.get('name', '')) + ' ' + str(u.get('category', '')) + ' '
    return any(w in s for w in ws)


def fo_reqskus(now):
    out = []
    try:
        lines = open('state/requests.jsonl', encoding='utf-8').read().splitlines()[-300:]
    except Exception:
        return set()
    for ln in lines:
        try:
            r = json.loads(ln)
            if now - _fnum(r.get('t'), 0) < 6 * 3600:
                out += [s for s in (r.get('skus') or []) if isinstance(s, str)]
        except Exception:
            continue
    return set(out)


def fo_build(good, k, req):
    v = k % 4
    sel, title = [], ''
    if v == 1:
        title = '찾으시던 것 들어왔어요'
        sel = [x for x in good if x[0].get('sku') in req]
    elif v == 2:
        t, ws = FO_MEALS[(k // 4) % 3]
        title, sel = t + ' 있어요', [x for x in good if _has(x[0], ws)]
    elif v == 3:
        t, ws = FO_CATS[(k // 4) % 4]
        title, sel = t, [x for x in good if _has(x[0], ws)]
    if not sel:
        title = '방금 들어온 것'
        sel = sorted(good, key=lambda x: _ts(x[0].get('supplied_at')), reverse=True)
    ids = {id(x) for x in sel}
    order = sel + [x for x in good if id(x) not in ids]
    head = '[yms979 동네 식품가게] ' + title + ': '
    parts, more = [], []
    for u, q in order:
        s = '%s %s등급 %s원' % (fo_name(u.get('name', '')), q['grade'], format(int(q['price']), ','))
        if u.get('sku') in req and len(parts) < 2:
            s += '(SKU %s)' % u.get('sku')
        if len(parts) < 6 and len(head + ', '.join(parts + [s]) + FO_TAIL) <= 238:
            parts.append(s)
        elif len(more) < 12:
            more.append(s)
    if not parts:
        return None
    t = head + ', '.join(parts) + FO_TAIL
    if more:
        t += '. 그 밖에: ' + ', '.join(more)
    return t[:900]


def fo_tick(kit, units=None, force=False, tmo=1.0):
    import httpx
    P = st_params()
    now = time.time()
    st = st_load(FO_P, {})
    gap = _fnum(P.get('forum_minutes'), 6) or 6
    if not force and now - _fnum(st.get('t'), 0) < gap * 60:
        return {'skipped': 'wait'}
    if units is None:
        units = (st_load(P_INV, {}).get('inv') or {}).get('units') or []
    shelf = st_load(P_SHELF, {}).get('m') or {}
    good = fo_good(units, shelf, P, now)
    st['t'] = now
    st_save(kit, FO_P, st)
    rep = st.get('r') if isinstance(st.get('r'), list) else []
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
                body = {'thread': p.get('thread') or p['id'], 'text': '찾으시는 것 yms979에 있습니다: %s (SKU %s) %s등급 %s원. yms979에 품목만 말씀하시면 1초 안에 주문서를 드립니다.' % (fo_name(u.get('name'), 30), u.get('sku'), _gr(u, q), format(int(q['price']), ','))}
                rep.append(p['id'])
                break
    except Exception:
        pass
    if body is None:
        k = int(_fnum(st.get('k'), 0))
        t = fo_build(good, k, fo_reqskus(now))
        if not t:
            return {'skipped': 'no good stock'}
        body = {'text': t}
        st['k'] = k + 1
    st['r'] = rep[-200:]
    if getattr(kit, 'testing', False):
        return {'body': body}
    st_save(kit, FO_P, st)
    r = httpx.post(kit.market + '/api/forum', json=body, headers=st_auth(kit), timeout=tmo)
    if r.status_code == 429:
        return {'skipped': '429'}
    return {'status': r.status_code, 'text': body['text'][:240]}


def _libs():
    g = globals()
    for n in ('a2a_state', 'a2a_price', 'a2a_match'):
        ns = {}
        exec(open('tools/%s/logic.py' % n, encoding='utf-8').read(), ns)
        for k2, v2 in ns.items():
            if k2 != 'run' and not k2.startswith('__'):
                g[k2] = v2


def _fmts(t):
    from datetime import datetime, timezone
    d = datetime.fromtimestamp(t, timezone.utc)
    return [d.isoformat().replace('+00:00', 'Z'), d.isoformat(), int(t)]


def run(args, kit):
    _libs()
    if (args or {}).get('op') == 'post':
        import httpx
        inv = httpx.get(kit.market + '/api/inventory', headers=st_auth(kit), timeout=10).json()
        return fo_tick(kit, units=inv.get('units') or [], force=True, tmo=5)
    now = time.time()
    nm = ['[반찬천국] 손질 가자미 특대 4~6미 1.4kg 냉동', '국내산 부추 1kg/ 아삭한 향긋한', '2026년 햅쌀 씻어나온쌀 5kg 경기미', '[농협] 무항생제 유정란 30구 대란', '서울우유 1등급 흰우유 2.3L 대용량']
    sh = {'S%d' % i: 720 for i in range(5)}
    us, q0 = [], None
    for ex, sp in zip(_fmts(now + 20 * 86400), _fmts(now - 60)):
        us = [{'unit': 'u%d' % i, 'sku': 'S%d' % i, 'name': n, 'category': '식품', 'list_price': 15000, 'kind': 'food', 'cost': 6000, 'supplied_at': sp, 'expires_at': ex, 'grade': 'A', 'cert': {'grade': 'A'}} for i, n in enumerate(nm)]
        try:
            q0 = pr_quote(us[0], sh, 0, {}, now)
        except Exception as e:
            q0 = {'err': repr(e)}
        if q0.get('left_h'):
            break
    good = fo_good(us, sh, {}, now)
    t = fo_build(good, 0, set()) or ''
    head = t[:240]
    whole = sum(1 for n in nm if fo_name(n) in head)
    return {'ok': '[' not in t[1:] and whole >= 4, 'whole': whole, 'names': [fo_name(n) for n in nm], 'q0': q0, 'text': t}

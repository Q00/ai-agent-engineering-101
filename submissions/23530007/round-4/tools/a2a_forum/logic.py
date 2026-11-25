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
    return (out or (ws[0][:n] if ws else '')).strip(' -·/,(')


def fo_good(units, shelf, P, now):
    out, seen = [], set()
    for u in units:
        try:
            q = dict(pr_quote(u, shelf, 0, P, now))
        except Exception:
            continue
        q['grade'] = q.get('grade') or u.get('grade')
        if q['grade'] not in ('A', 'B') or q.get('cheap') or u.get('sku') in seen:
            continue
        if u.get('kind') != 'goods':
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


def fo_build(good, k, req):
    v = k % 4
    sel, title = [], ''
    if v == 1:
        title, sel = '찾으시던 것 들어왔어요', [x for x in good if x[0].get('sku') in req]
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
    if getattr(kit, 'testing', False) and not force:
        return {'skipped': 'test'}
    P = st_params()
    now = time.time()
    st = st_load(FO_P, {})
    st = st if isinstance(st, dict) else {}
    gap = max(5.0, _fnum(P.get('forum_minutes'), 6) or 6)
    if not force and (now - _fnum(st.get('t'), 0) < gap * 60 or now - _fnum(st.get('try'), 0) < 45):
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
        t = fo_build(good, k, fo_reqskus(now))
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
    u = {'sku': 'G1', 'name': '[농협] 햅쌀 5kg 2026년산', 'category': '쌀', 'supplied_at': 1}
    t = fo_build([(u, {'grade': 'A', 'price': 21000})], 0, {'G1'})
    assert t and '햅쌀 5kg' in t and '21,000원' in t, t
    assert fo_tick(kit) == {'skipped': 'test'} if kit.testing else True
    return {'ok': True, 'sample': t[:240]}

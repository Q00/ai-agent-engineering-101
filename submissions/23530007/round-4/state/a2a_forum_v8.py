import json, time, re, hashlib
FO_P = 'state/forum_last.json'
FO_F = 'state/forum_focus.json'
FO_FEAT = [['Gab7c8b3d', '계란 20구'], ['G02f9f99c', '총각김치'], ['G5c96ee78', '실큰두부'], ['Gdd41552f', '콩나물']]
FO_HEAD = 'yms979 동네 식품가게: '
FO_FH = '[yms979 덕배네] 오늘 장보기: '
FO_FT = ' — 한 상품 한 가격, 말씀하시면 바로 결제서 드려요'
FO_TAILS = [' — 품목이나 SKU로 yms979에 물어보세요', ' — 결제 전 재고 확인은 yms979에', ' — 상품명·SKU로 문의 주세요']
FO_ASK = ('있나요', '있어요', '어디서', '어디에', '찾아요', '찾습니다', '찾고', '구해요', '구합니다', '파는 곳', '파나요')
FO_BAD = ('고장', '불량', '환불', '상했', '깨졌', '망가', '거절', '늦', '못 받', '안 왔', '불만')
FO_CHK = '상품명이나 SKU로 물어보시면 재고와 조건을 다시 안내드립니다. 결제 전 다시 확인해 주세요.'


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


def fo_focus(f, good, now, k=0):
    if not isinstance(f, dict) or now - _fnum(f.get('built_at'), 0) > 1200:
        return None
    by = {x[0].get('sku'): x for x in good}
    parts = []
    for it in f.get('items') or []:
        s = it.get('sku') if isinstance(it, dict) else None
        if s not in by or any(s in p for p in parts):
            continue
        u, q = by[s]
        parts.append('%s %s %s원' % (it.get('short') or fo_name(u.get('name', '')), q['grade'], format(int(q['price']), ',')))
    if not parts:
        return None
    r = k % len(parts)
    parts = parts[r:] + parts[:r]
    out = []
    for s in parts:
        if len(FO_FH + ' · '.join(out + [s]) + FO_FT) <= 238:
            out.append(s)
    return FO_FH + ' · '.join(out) + FO_FT if out else None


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
    tail = FO_TAILS[k % len(FO_TAILS)]
    out = []
    for s in parts:
        if len(FO_HEAD + ', '.join(out + [s]) + tail) <= 238:
            out.append(s)
    if not out:
        return None
    return FO_HEAD + ', '.join(out) + tail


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


def fo_pick(text, others, me='yms979'):
    t = str(text or '').lower()
    if any(o and len(o) >= 2 and o.lower() in t for o in others):
        return None
    if me.lower() in t:
        return 'mine'
    if any(w in t for w in FO_ASK):
        return 'ask'
    return None


def fo_left(h):
    h = _fnum(h, 0)
    return '%d일' % (h // 24) if h >= 48 else '%d시간' % h


def fo_reply(kind, text, pid, u, q):
    i = int(hashlib.md5(str(pid).encode()).hexdigest(), 16) % 3
    bad = any(w in str(text) for w in FO_BAD)
    info = ''
    if u and q:
        info = '%s (SKU %s) %s등급 %s원, 남은 기한 %s' % (fo_name(u.get('name', ''), 30), u.get('sku'), q.get('grade') or u.get('grade'), format(int(q['price']), ','), fo_left(q.get('left_h')) if u.get('kind') != 'goods' else '보증 없음')
    if kind == 'mine' and bad:
        s = '불편을 드려 죄송합니다. 해당 건은 장부에서 주문 내역을 확인하겠습니다.'
        return s + (' 지금 재고는 ' + info + '입니다. ' if info else ' ') + FO_CHK
    if not info:
        return None
    a = ['현재 재고: ', '지금 있는 것은 ', '확인된 재고는 '][i]
    return a + info + '입니다. ' + FO_CHK


def fo_tick(kit, units=None, force=False, tmo=1.0):
    import httpx
    if getattr(kit, 'testing', False) and not force:
        return {'skipped': 'test'}
    P = st_params()
    now = time.time()
    st = st_load(FO_P, {})
    st = st if isinstance(st, dict) else {}
    if not force and (now - _fnum(st.get('t'), 0) < _fmin() or now - _fnum(st.get('try'), 0) < 45):
        return {'skipped': 'wait'}
    st['try'] = now
    st_save(kit, FO_P, st)
    if units is None:
        units = (st_load(P_INV, {}).get('inv') or {}).get('units') or []
    shelf = st_load(P_SHELF, {}).get('m') or {}
    good = fo_good(units, shelf, P, now)
    rep = st.get('r') if isinstance(st.get('r'), list) else []
    rt = [x for x in (st.get('rt') or []) if isinstance(x, (int, float)) and now - x < 1800]
    k = int(_fnum(st.get('k'), 0))
    n = int(_fnum(st.get('n'), 0))
    body = None
    if len(rt) < 2 and n % 3 == 2 and bool(((P.get('forum_thread_reply') if isinstance(P, dict) else None) or {}).get('on', False)):
        try:
            sh = httpx.get(kit.market + '/api/shops', timeout=tmo).json().get('shops', [])
            others = [s.get('name') for s in sh if s.get('name') != kit.name]
            ps = httpx.get(kit.market + '/api/forum', params={'limit': 30}, timeout=tmo).json()
            ps = ps.get('posts', []) if isinstance(ps, dict) else ps
            for p in ps:
                if p.get('role') != 'buyer' or p.get('id') in rep:
                    continue
                tx = str(p.get('text', ''))
                kind = fo_pick(tx, others, kit.name)
                if not kind:
                    continue
                f = m_find(tx, {}, [x[0] for x in good])
                u = q = None
                if f.get('units') and not f.get('similar'):
                    u = f['units'][0]
                    q = pr_quote(u, shelf, 0, P, now)
                t = fo_reply(kind, tx, p.get('id'), u, q)
                if t:
                    body = {'thread': p.get('thread') or p['id'], 'text': t}
                    rep = (rep + [p.get('id')])[-50:]
                    rt.append(now)
                    break
        except Exception:
            pass
    if body is None:
        t = None
        try:
            t = fo_focus(st_load(FO_F, {}), good, now, k)
        except Exception:
            t = None
        t = t or fo_build(good, k, fo_reqskus(now), P)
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
    st.update({'t': now, 'n': n + 1, 'k': k + (0 if 'thread' in body else 1), 'r': rep, 'rt': rt})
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
    assert t.startswith('yms979 동네 식품가게:') and 'SKU Gab7c8b3d' in t and '6,900원' in t and '40구' not in t and len(t) <= 240, t
    now = time.time()
    f = {'built_at': now - 60, 'items': [{'sku': 'G02f9f99c', 'short': '총각김치 2kg', 'price': 8330, 'grade': 'B'}, {'sku': 'Gab7c8b3d', 'short': '한계란 1번', 'price': 8040, 'grade': 'B'}, {'sku': 'Gdd41552f', 'short': '콩나물', 'price': 1, 'grade': 'C'}]}
    ft = fo_focus(f, us, now)
    assert ft.startswith('[yms979 덕배네]') and '총각김치' not in ft and '8,040' not in ft and '한계란 1번 A 6,900원' in ft and '콩나물 B 1,900원' in ft and len(ft) <= 240, ft
    assert fo_focus(dict(f, built_at=now - 4000), us, now) is None and fo_focus(f, [], now) is None
    assert fo_pick('골목상회 계란 상했어요, 계란 있나요', ['골목상회'], 'yms979') is None
    assert fo_pick('계란 어디서 사요?', ['골목상회'], 'yms979') == 'ask'
    r = fo_reply('ask', '계란 있나요', 'p1', us[0][0], {'grade': 'A', 'price': 6900, 'left_h': 30})
    assert 'SKU Gab7c8b3d' in r and '30시간' in r, r
    assert '죄송' in fo_reply('mine', '상했어요', 'p2', None, None)
    assert fo_tick(kit) == {'skipped': 'test'} if kit.testing else True
    return {'ok': True, 'sample': ft}


def _fmin():
    try:
        import json as _j
        v = float(_j.load(open('ops/params.json', encoding='utf-8')).get('forum_minutes'))
        return int(v * 60) if v >= 1 else 300
    except Exception:
        return 300

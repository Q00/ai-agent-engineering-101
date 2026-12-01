import json, math, time, uuid
STATE = 'handler_state.json'
LEDGER = 'ledger.jsonl'
SHOP_NAME = 'choo-chu'
ACCEPT = ['살게요', '살래요', '그걸로 할게요', '주세요']
REJECT = ['보류', '말고', '안 살', '생각', '다음에']
HAGGLE = ['깎', '할인', '비싸', '싸게', '더 싸']
MODS = ['국내산', '국산', '개', '봉', 'kg', 'g', '팩', '묶음']
ONE = ['쌀', '김', '차', '무', '파', '떡']

def _load(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default

def _save(path, obj):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False)

def _append(path, rec):
    rec['ts'] = int(time.time())
    with open(path, 'a', encoding='utf-8') as f:
        f.write(json.dumps(rec, ensure_ascii=False) + '\n')

def _tokens(text):
    out = []
    for raw in text.replace(',', ' ').replace('?', ' ').replace('!', ' ').replace('.', ' ').split():
        t = ''.join(ch for ch in raw if not ch.isdigit()).strip()
        if not t or t in MODS:
            continue
        for m in sorted(MODS, key=len, reverse=True):
            if t.endswith(m) and len(t) > len(m):
                t = t[:-len(m)]
                break
        if len(t) >= 2 or t in ONE:
            out.append(t)
    return out

def _floor(lp):
    return int(math.ceil((lp * 0.75 * 1.1 + 210) / 0.99))

def _price(lp, step):
    fl = _floor(lp)
    if step <= 0:
        return lp
    if step == 1:
        return max(fl, int(round(lp * 0.9)))
    if step == 2:
        return max(fl, int(round(lp * 0.8)))
    return fl

def _segs(cat):
    return [s.strip() for s in str(cat).replace('>', '/').split('/') if s.strip()]

def _find(tokens, units):
    named = [u for u in units if any(t in str(u.get('name', '')) for t in tokens)]
    if named:
        return min(named, key=lambda u: u.get('list_price', 0)), 'name'
    cats = []
    for u in units:
        segs = _segs(u.get('category', ''))
        last = segs[-1] if segs else ''
        if last and any(t in last for t in tokens):
            cats.append(u)
    if cats:
        return min(cats, key=lambda u: u.get('list_price', 0)), 'category'
    return None, None

def _units(args, kit):
    if '_inventory' in args:
        inv = args['_inventory']
    else:
        import httpx
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
        inv = r.json()
    if isinstance(inv, dict):
        inv = inv.get('units', [])
    return [u for u in inv if isinstance(u, dict) and u.get('unit')]

def _checkout(kit, st, sp, lp_path, ctx, who, sess, reserved, units, now):
    uid = sess['unit']
    cur = None
    for u in units:
        if u.get('unit') == uid:
            cur = u
            break
    if cur is None:
        return {'reply': '죄송합니다. 그 상품은 방금 품절됐어요. 다른 상품을 보시겠어요?', 'state': 'input_required'}
    r = reserved.get(uid)
    if r and r.get('session') != ctx and r.get('until', 0) > now:
        return {'reply': '죄송합니다. 그 상품은 방금 다른 손님이 결제 중이라 지금은 내드릴 수 없어요.', 'state': 'input_required'}
    reserved[uid] = {'session': ctx, 'until': now + 600}
    sess['checked'] = True
    payload = {'id': 'co-' + uuid.uuid4().hex[:12], 'shop': SHOP_NAME, 'shop_url': kit.shop_url, 'item': sess['sku'], 'price': int(sess['price']), 'task': 'purchase-' + uuid.uuid4().hex[:10], 'currency': 'credits', 'iat': now, 'unit': uid}
    cert = str(cur.get('cert') or '')
    if cert:
        payload['cert'] = cert
    grade = str(cur.get('grade') or '')
    if grade in ('A', 'B', 'C'):
        payload['claim'] = grade
    jwt = kit.sign_jwt(payload, 'shop')
    _save(sp, st)
    _append(lp_path, {'kind': 'deal', 'customer': who, 'message': 'accept', 'sku': sess['sku'], 'asked_price': sess['list'], 'final_price': sess['price'], 'sold': False, 'result': 'checkout_issued'})
    return {'reply': '결제 요청 드립니다. ' + sess['name'] + ' ' + format(int(sess['price']), ',') + '원, 10분 동안 이 상품을 잡아 둘게요.', 'data': {'checkout_jwt': jwt}, 'state': 'completed'}

def run(args, kit):
    text = str(args.get('text', '') or '')
    ctx = str(args.get('context_id') or args.get('task_id') or 'default')
    who = str(args.get('claimed_from') or 'unknown')
    sp = args.get('_state', STATE)
    lp_path = args.get('_ledger', LEDGER)
    st = _load(sp, {'sessions': {}, 'reserved': {}})
    now = int(time.time())
    reserved = st.setdefault('reserved', {})
    for k in [k for k, v in reserved.items() if v.get('until', 0) <= now]:
        del reserved[k]
    sessions = st.setdefault('sessions', {})
    sess = sessions.get(ctx)
    units = _units(args, kit)
    free = [u for u in units if u.get('unit') not in reserved or reserved[u['unit']].get('session') == ctx]
    tokens = _tokens(text)
    accept = any(a in text for a in ACCEPT) and not any(r in text for r in REJECT)
    if accept and sess and sess.get('price') and not sess.get('checked'):
        other = False
        if tokens:
            u2, _ = _find(tokens, units)
            if u2 and u2.get('unit') != sess['unit']:
                other = True
        if not other:
            return _checkout(kit, st, sp, lp_path, ctx, who, sess, reserved, units, now)
    if not tokens or len(tokens) > 3:
        return {'defer': True}
    u, how = _find(tokens, free)
    if u is None:
        if sess:
            return {'reply': '알겠습니다. 다른 품목이 필요하시면 말씀해 주세요.', 'state': 'input_required'}
        return {'defer': True}
    lp = int(u.get('list_price', 0) or 0)
    same = bool(sess) and sess.get('unit') == u['unit']
    prev = int(sess.get('step', 0)) if same else 0
    step = min(prev + 1, 3) if (same and any(h in text for h in HAGGLE)) else prev
    price = _price(lp, step)
    sess = {'unit': u['unit'], 'sku': str(u.get('sku', '')), 'name': str(u.get('name', '')), 'list': lp, 'price': price, 'step': step, 'checked': False}
    sessions[ctx] = sess
    _save(sp, st)
    grade = str(u.get('grade', '') or '')
    _append(lp_path, {'kind': 'inquiry', 'customer': who, 'message': text[:300], 'sku': sess['sku'], 'asked_price': lp, 'final_price': price, 'sold': False, 'result': 'offered'})
    note = ' 이 가격이 최저가입니다.' if (step > 0 and price == _floor(lp)) else ''
    return {'reply': sess['name'] + ' 현재 등급 ' + grade + ', ' + format(price, ',') + '원입니다.' + note + ' 이걸로 하시려면 살게요라고 말씀해 주세요.', 'state': 'input_required'}

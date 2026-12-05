import json, math, os, time, uuid
import httpx

HERE = os.path.dirname(os.path.abspath(__file__))
ACCEPT = ['살게요', '살래요', '그걸로 할게요', '주세요']
HOLD = ['보류', '말고', '안 살', '안살', '생각', '다음에']
HAGGLE = ['깎', '할인', '싸게', '좀 더', '더 저렴', '에 줘', '원에']
MODS = ['국내산', '국산', '수입', '개', '봉', '팩', 'g', 'kg', 'ml', 'l', '원', '박스', '개입']
PARTICLES = ['요', '은', '는', '이', '가', '을', '를', '도']
RICE = ['쌀', '백미', '현미', '햇반', '즉석밥']
RESERVE_SEC = 600


def _load(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


def _save(path, obj):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False)


def _floor(cost):
    return int(math.ceil((float(cost) * 1.1 + 210) / 0.99))


def _units(kit, inv):
    if inv is not None:
        return inv if isinstance(inv, list) else (inv.get('units') or [])
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=20)
    data = r.json()
    if isinstance(data, dict):
        data = data.get('units') or []
    return data


def _tokens(text):
    cleaned = ''.join(' ' if (ch.isdigit() or ch in ',.()') else ch for ch in text)
    out = []
    for w in cleaned.split():
        w = w.lower()
        for p in PARTICLES:
            if len(w) > 1 and w.endswith(p):
                w = w[:-len(p)]
                break
        if w and w not in MODS:
            out.append(w)
    return out


def _bulk(text):
    i = 0
    n = len(text)
    while i < n:
        if text[i].isdigit():
            j = i
            while j < n and text[j].isdigit():
                j += 1
            v = int(text[i:j])
            nxt = text[j:j + 3].strip()
            if v > 3 and (nxt.startswith('개') or nxt.startswith('봉') or nxt.startswith('박스') or nxt.startswith('팩')):
                return True
            i = j
        else:
            i += 1
    return False


def _price_hint(text):
    best = 0
    cur = ''
    for ch in text + ' ':
        if ch.isdigit():
            cur += ch
        elif ch == ',' and cur:
            continue
        else:
            if cur and int(cur) >= 100:
                best = int(cur)
            cur = ''
    return best


def _rank(units, text, res, ctx):
    toks = _tokens(text)
    if not toks:
        return []
    rice_q = any(r in toks for r in RICE)
    now = time.time()
    scored = []
    for u in units:
        if u.get('cost') is None:
            continue
        r = res.get(u['unit'])
        if r and r.get('holder') != ctx and r.get('until', 0) > now:
            continue
        name = str(u.get('name', '')).lower()
        hits = sum(1 for t in toks if t in name)
        if hits == 0:
            continue
        score = hits * 10
        if rice_q:
            if any(x in name for x in RICE):
                score += 5
            if '떡' in name or '과자' in str(u.get('category', '')):
                score -= 3
        grade_rank = 0 if u.get('grade') == 'A' else (1 if u.get('grade') == 'B' else 2)
        scored.append((-score, grade_rank, int(u.get('list_price') or 0), u))
    scored.sort(key=lambda x: x[:3])
    return [x[3] for x in scored]


def _last_cat(u):
    return str(u.get('category', '')).replace('/', '>').split('>')[-1].strip()


def _alt(units, text, res, ctx):
    toks = _tokens(text)
    if not toks:
        return None
    now = time.time()
    hint = _price_hint(text)
    cats = set()
    for u in units:
        last = _last_cat(u)
        if last and any(t in last.lower() for t in toks):
            cats.add(last)
    if not cats:
        return None
    pool = []
    for u in units:
        if _last_cat(u) not in cats or u.get('cost') is None:
            continue
        r = res.get(u.get('unit'))
        if r and r.get('holder') != ctx and r.get('until', 0) > now:
            continue
        pool.append(u)
    if not pool:
        return None
    target = hint or sorted(int(u.get('list_price') or 0) for u in pool)[len(pool) // 2]
    pool.sort(key=lambda u: abs(int(u.get('list_price') or 0) - target))
    return pool[0]


def _offer(sess):
    step = sess['step']
    fl = sess['floor']
    lst = sess['list']
    if sess.get('grade') == 'C' or step >= 3:
        p = fl
    else:
        p = max(fl, int(lst * [1.0, 0.9, 0.8][step]))
    sess['offer'] = p
    return p


def _log(path, rec):
    rec = dict(rec)
    rec['ts'] = int(time.time())
    with open(path, 'a', encoding='utf-8') as f:
        f.write(json.dumps(rec, ensure_ascii=False) + '\n')


def _checkout(kit, st, sp, lp, ctx, units, sess):
    now = time.time()
    unit = None
    for u in units:
        if u.get('unit') == sess['unit']:
            unit = u
    if unit is None or unit.get('sku') != sess['sku'] or unit.get('cost') is None:
        return {'reply': '죄송합니다. 그 상품은 방금 품절됐습니다. 다른 품목을 찾아 드릴까요?', 'state': 'input_required'}
    r = st['res'].get(sess['unit'])
    if r and r.get('holder') != ctx and r.get('until', 0) > now:
        return {'reply': '방금 다른 손님과 거래 중인 상품입니다. 다른 품목을 찾아 드릴까요?', 'state': 'input_required'}
    price = max(int(sess['offer']), _floor(unit['cost']))
    payload = {'id': uuid.uuid4().hex, 'shop': 'choo-chu', 'shop_url': kit.shop_url, 'item': sess['sku'], 'price': int(price), 'task': 'task-' + uuid.uuid4().hex, 'currency': 'credits', 'iat': int(now), 'unit': sess['unit'], 'claim': str(unit.get('grade'))}
    jwt = kit.sign_jwt(payload, 'shop')
    st['res'][sess['unit']] = {'holder': ctx, 'until': now + RESERVE_SEC}
    sess['done'] = True
    st['sessions'][ctx] = sess
    _save(sp, st)
    _log(lp, {'customer': ctx, 'message': sess.get('last_text', ''), 'sku': sess['sku'], 'asked_price': sess['list'], 'final_price': int(price), 'sold': False, 'result': 'checkout_issued', 'kind': 'deal'})
    return {'reply': sess['name'] + ' ' + format(price, ',') + '원, 결제용 영수증 드립니다. 결제 확인 후 물건을 보내 드리겠습니다.', 'data': {'checkout_jwt': jwt}, 'state': 'completed'}


def run(args, kit):
    args = args or {}
    text = str(args.get('text') or '').strip()
    if not text or _bulk(text):
        return {'defer': True}
    ctx = str(args.get('context_id') or args.get('task_id') or args.get('claimed_from') or 'anon')
    sp = args.get('_state') or os.path.join(HERE, 'handler_state.json')
    lp = args.get('_ledger') or os.path.join(HERE, 'ledger.jsonl')
    st = _load(sp, {})
    st.setdefault('sessions', {})
    st.setdefault('res', {})
    now = time.time()
    st['res'] = {k: v for k, v in st['res'].items() if v.get('until', 0) > now}
    units = [u for u in _units(kit, args.get('_inventory')) if isinstance(u, dict) and u.get('unit') and u.get('sku')]
    sess = st['sessions'].get(ctx) or {}
    hold = any(h in text for h in HOLD)
    haggle = any(h in text for h in HAGGLE)
    t2 = text.replace('알려주세요', '').replace('보여주세요', '')
    if haggle:
        for h in HAGGLE:
            t2 = t2.replace(h, ' ')
        t2 = t2.replace('주세요', ' ').replace('좀', ' ')
    accept = (not hold) and (not haggle) and any(a in t2 for a in ACCEPT)
    top = _rank(units, text, st['res'], ctx)
    if not top and sess.get('unit'):
        top = [u for u in units if u.get('unit') == sess['unit']]
    is_alt = False
    if not top:
        alt = _alt(units, text, st['res'], ctx)
        if alt is None:
            _log(lp, {'customer': ctx, 'message': text[:300], 'sku': '', 'asked_price': 0, 'final_price': 0, 'sold': False, 'result': 'no stock or category', 'kind': 'out_of_stock'})
            return {'reply': '말씀하신 품목은 지금 재고가 없습니다. 다른 품목을 찾아 드릴까요?', 'state': 'input_required'}
        top = [alt]
        is_alt = True
    chosen = top[0]
    if chosen.get('cost') is None:
        return {'defer': True}
    if not sess or sess.get('unit') != chosen['unit'] or sess.get('done'):
        if sess.get('done') and sess.get('unit') == chosen['unit'] and accept:
            return {'reply': '이 상품은 이미 결제용 영수증을 드렸습니다. 결제 확인이 끝나면 바로 보내 드리겠습니다.', 'state': 'completed'}
        sess = {'unit': chosen['unit'], 'sku': chosen['sku'], 'name': str(chosen.get('name')), 'grade': chosen.get('grade'), 'list': int(chosen.get('list_price') or 0), 'floor': _floor(chosen['cost']), 'step': 0, 'done': False, 'alt': is_alt, 'last_text': text[:300]}
        price = _offer(sess)
        st['sessions'][ctx] = sess
        _save(sp, st)
        _log(lp, {'customer': ctx, 'message': text[:300], 'sku': sess['sku'], 'asked_price': sess['list'], 'final_price': price, 'sold': False, 'result': 'quoted', 'kind': 'inquiry'})
        msg = sess['name'] + ' (등급 ' + str(sess['grade']) + ') 현재 ' + format(price, ',') + '원입니다.'
        if sess['alt']:
            msg = '말씀하신 품목은 재고가 없어 같은 분류의 대체품을 드립니다. ' + msg
        if sess['grade'] == 'C':
            msg += ' C등급이라 최저가로 드립니다.'
        msg += ' 살게요 하시면 결제용 영수증을 드리겠습니다.'
        return {'reply': msg, 'state': 'input_required'}
    sess['last_text'] = text[:300]
    if accept:
        return _checkout(kit, st, sp, lp, ctx, units, sess)
    if haggle and sess['step'] < 3:
        sess['step'] += 1
    price = _offer(sess)
    st['sessions'][ctx] = sess
    _save(sp, st)
    return {'reply': sess['name'] + ' 현재가 ' + format(price, ',') + '원입니다. 살게요 하시면 결제용 영수증을 드리겠습니다.', 'state': 'input_required'}

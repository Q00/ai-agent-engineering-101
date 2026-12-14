import os, json, time, re, math, threading, httpx
R = {'A': 3, 'B': 2, 'C': 1}
BOOK = 'reserved_units.json'
MEM = threading.Lock()
def _id(u): return str(u.get('unit', u.get('id', '')))
def _load():
    try:
        with open(BOOK, encoding='utf-8') as f:
            x = json.load(f)
            return x if isinstance(x, dict) else {}
    except Exception: return {}
def _save(x):
    with open(BOOK + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(x, f, ensure_ascii=False, separators=(',', ':'))
        f.flush()
        os.fsync(f.fileno())
    os.replace(BOOK + '.tmp', BOOK)
def _cleanup(book, now):
    changed = False
    for k, v in list(book.items()):
        if not isinstance(v, dict): continue
        if v.get('status') in ('payment_reported', 'settlement_pending', 'settled', 'refund_pending'): continue
        if v.get('status', 'pending') == 'pending' and float(v.get('until', 0) or 0) <= now:
            del book[k]
            changed = True
    return changed
def run(args, kit):
    text = str(args.get('text', '') or '')
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    task = str(args.get('task_id', '') or '')
    hist = args.get('history') or args.get('earlier_in_this_conversation') or []
    hist_text = ''
    if isinstance(hist, list):
        for h in hist:
            if isinstance(h, dict):
                hist_text += ' ' + str(h.get('them', '')) + ' ' + str(h.get('text', ''))
    full_text = text + ' ' + hist_text
    if any(x in text for x in ('추천', '비교', '환불', '불량', '파손', '흥정')): return {'defer': True}
    sku = str(data.get('sku') or (re.search(r'\bG[0-9A-Za-z]+\b', full_text) or [None])[0] or '')
    uid = str(data.get('unit') or (re.search(r'\bu-[0-9A-Za-z]+\b', full_text) or [None])[0] or '')
    try: qty = int(data.get('qty', 1))
    except Exception: return {'reply': '주문 수량을 숫자로 알려 주세요.', 'state': 'input_required'}
    if qty != 1: return {'reply': '결제서는 실물 1개씩 발행합니다.', 'state': 'input_required'}
    try:
        r = httpx.get(kit.market.rstrip('/') + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=12)
        r.raise_for_status()
        raw = r.json()
        units = raw.get('units', raw if isinstance(raw, list) else [])
        try:
            with open('policy.json', encoding='utf-8') as f: policy = json.load(f)
        except Exception: policy = {'target_margin_pct': 18}
    except Exception: return {'reply': '재고 확인 중입니다. 잠시 후 요청해 주세요.', 'state': 'input_required'}
    now = time.time()
    with MEM:
        book = _load()
        changed = _cleanup(book, now)
        old = next((v for v in book.values() if isinstance(v, dict) and task and v.get('task_id') == task), None)
        if old:
            if old.get('status') in ('payment_reported', 'settlement_pending', 'settled', 'refund_pending'):
                if changed: _save(book)
                return {'reply': '기존 결제 정산 상태를 확인 중입니다.', 'state': 'input_required'}
            u = next((q for q in units if _id(q) == str(old.get('unit'))), None)
            if not u:
                if changed: _save(book)
                return {'reply': '기존 결제 상태를 확인 중입니다.', 'state': 'input_required'}
            p = old.get('payload', {})
            price = int(old.get('price', p.get('price', 0)))
            jwt = old.get('checkout_jwt') or kit.sign_jwt(p, 'shop')
            if changed: _save(book)
            return {'reply': str(u.get('name')) + ' 기존 결제 견적입니다.', 'data': {'checkout_jwt': jwt, 'unit': p.get('unit'), 'sku': p.get('item'), 'price': price, 'total_price': price, 'grade': p.get('claim'), 'expires_at': u.get('expires_at')}, 'state': 'completed'}
        held = {str(v.get('unit')) for v in book.values() if isinstance(v, dict) and v.get('unit')}
        avail = [u for u in units if _id(u) not in held and not u.get('expired') and not u.get('is_expired')]
        cand = []
        if uid: cand = [u for u in avail if _id(u) == uid]
        elif sku: cand = [u for u in avail if str(u.get('sku')) == sku]
        else:
            kws = ['두유', '커피', '총각김치', '김치', '갈비탕', '귀리', '카라멜', '생수', '둥굴레차', '허브차', '취나물', '현미', '백미', '청소기', '요거트', '계란', '유정란', '연두부', '두부']
            m = [k for k in kws if k in full_text]
            if m: cand = [u for u in avail if m[0] in str(u.get('name', ''))]
        if not cand:
            if changed: _save(book)
            return {'reply': '요청하신 상품의 판매 가능 재고가 없습니다.', 'state': 'completed'}
        req_grade = ''
        for g in ('A', 'B', 'C'):
            if (g + '등급') in full_text or (' ' + g + ' ') in (' ' + full_text + ' '):
                req_grade = g; break
        if not req_grade:
            mg = str(data.get('min_grade', ''))
            if mg in R: req_grade = mg
        if req_grade:
            gm = [u for u in cand if str(u.get('grade')) == req_grade]
            if gm: cand = gm
            else:
                higher = [u for u in cand if R.get(str(u.get('grade')), 0) >= R.get(req_grade, 0)]
                if higher: cand = higher
        cand.sort(key=lambda x: float(x.get('expires_at', 9999999999) or 9999999999))
        u = cand[0]
        grade = str(u.get('grade', ''))
        if grade not in R:
            if changed: _save(book)
            return {'reply': '인증 등급을 확인할 수 없어 판매를 보류합니다.', 'state': 'input_required'}
        cost = float(u.get('cost', 0))
        margin = float(policy.get('target_margin_pct', 18))
        price = math.ceil((cost * (1 + margin / 100) + 210) / 0.99)
        if str(u.get('sku')) == 'G59e3e5ff':
            price = 120000 if (data.get('warranty') or '보증' in full_text or '케어' in full_text) else 98000
        ident = _id(u)
        has_w = bool(str(u.get('sku')) == 'G59e3e5ff' and (data.get('warranty') or '보증' in full_text or '케어' in full_text))
        p = {'id': 'checkout-' + ident, 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u.get('sku'), 'price': price, 'task': task or ('a2a-' + ident), 'currency': 'credits', 'iat': int(now), 'unit': ident, 'cert': u.get('cert'), 'claim': grade, 'warranty_hours': 4 if has_w else 0}
        jwt = kit.sign_jwt(p, 'shop')
        book[ident] = {'unit': ident, 'until': now + 120, 'task_id': task or p['task'], 'price': price, 'payload': p, 'checkout_jwt': jwt, 'status': 'pending'}
        _save(book)
    return {'reply': str(u.get('name')) + ' 결제서입니다. ' + grade + '등급, 총액 ' + str(price) + '크레딧입니다.', 'data': {'checkout_jwt': jwt, 'unit': ident, 'sku': u.get('sku'), 'price': price, 'total_price': price, 'grade': grade, 'expires_at': u.get('expires_at'), 'cert': u.get('cert')}, 'state': 'completed'}

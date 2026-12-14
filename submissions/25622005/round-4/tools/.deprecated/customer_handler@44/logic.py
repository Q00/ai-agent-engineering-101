import httpx, json, re, time, math, datetime

def fmt_exp(ts, now):
    if not isinstance(ts, (int, float)) or ts <= 0:
        return '기한미상'
    dt = datetime.datetime.fromtimestamp(ts, datetime.timezone(datetime.timedelta(hours=9)))
    hrs = max(0, int((ts - now) // 3600))
    return f"{dt.strftime('%Y-%m-%d %H:%M KST')} (남음 약 {hrs}시간)"

def parse_wanted(t):
    out = set()
    for m in re.finditer(r'(?<!\d)(\d[\d,]{2,})(\s*(?:원|credits?|ml|g|kg|구|개|롤|팩|봉|m|년|시간|일|월))?', t, re.I):
        num_s = m.group(1)
        unit = (m.group(2) or '').strip().lower()
        if unit and unit not in ('원', 'credit', 'credits'):
            continue
        v = int(num_s.replace(',', ''))
        if unit in ('원', 'credit', 'credits'):
            out.add(v)
        elif v >= 1000 and not (2020 <= v <= 2035):
            out.add(v)
    return out

QTY_RE = re.compile(r'^\d+(?:[.,]\d+)?(?:g|kg|ml|l|개|개입|입|봉|팩|병|캔|롤|구|포|box|박스|묶음|세트|매|장|m|cm|mm|인분|원|credits?)?$', re.I)
JOSA_RE = re.compile(r'(이랑|하고|으로|은|는|이|가|을|를|의|도|만|요|에|로|와|과|랑)$')

def is_qty_tok(w):
    return bool(QTY_RE.match(w))

def run(a, k):
    t = str(a.get('text', '')).strip()
    if any(x in t for x in ('흥정', '할인', '깎아', '비싸', '복합')):
        return {'defer': True}
    now = int(time.time())
    if k.testing:
        inv = [
            {'unit': 'u1', 'sku': 'G00c60e91', 'name': 'UCC 하와이 코나 커피 337ml 12개입', 'cost': 5000, 'grade': 'B', 'expires_at': now + 3600 * 356, 'cert': {'id': 'c1'}},
            {'unit': 'u2', 'sku': 'G00c60e91', 'name': 'UCC 하와이 코나 커피 337ml 12개입', 'cost': 6000, 'grade': 'A', 'expires_at': now + 3600 * 612, 'cert': {'id': 'c2'}},
            {'unit': 'u3', 'sku': 'G3c4127d8', 'name': '2026년 햅쌀 국산 백미 쌀 2kg 소포장 상등급', 'cost': 4000, 'grade': 'B', 'expires_at': now + 3600 * 460},
            {'unit': 'u4', 'sku': 'G010b96aa', 'name': '고구마스틱 500g 대용량과자', 'cost': 2000, 'grade': 'B', 'expires_at': now + 3600 * 500},
            {'unit': 'u5', 'sku': 'G99999999', 'name': '국산 손두부 300g', 'cost': 1500, 'grade': 'A', 'expires_at': now + 3600 * 200}
        ]
        rows = [
            {'unit': 'u1', 'sku': 'G00c60e91', '등급': 'B', '가격': 5645},
            {'unit': 'u2', 'sku': 'G00c60e91', '등급': 'A', '가격': 7384},
            {'unit': 'u3', 'sku': 'G3c4127d8', '등급': 'B', '가격': 4659},
            {'unit': 'u4', 'sku': 'G010b96aa', '등급': 'B', '가격': 3246},
            {'unit': 'u5', 'sku': 'G99999999', '등급': 'A', '가격': 2500}
        ]
    else:
        try:
            q = json.load(open('prices.json', encoding='utf8'))
            rows = q.get('prices', []) if isinstance(q, dict) else q
            r = httpx.get(k.market + '/api/inventory', headers={'authorization': 'Bearer ' + k.token('shop')}, timeout=15)
            r.raise_for_status()
            inv = r.json().get('units', [])
        except Exception:
            return {'defer': True}
    try:
        q = json.load(open('reservations.json', encoding='utf8'))
        q = q if isinstance(q, dict) else {str(x.get('unit')): x for x in q}
    except Exception:
        q = {}
    active = {u: v for u, v in q.items() if isinstance(v, dict) and now - int(v.get('ts', 0)) < 600}
    stop = {
        '얼마', '가격', '재고', '있나요', '있어요', '주세요', '한팩', '한개', '살게요', '구매', '주문', '어떻게',
        '결제', '결제서', '체크아웃', '주문서', '안내', '보내', '보내주세요', '확정입니다', '조건', '그걸로',
        '소비기한', '유통기한', '기한', '정확한', '지금', '가능한', '서명', '확인', '부탁', '부탁드려요',
        '부탁드립니다', '알려주세요', '알려주시고', '등급', '아까', '말씀드린', '용량', '품목', '상품', '상품명',
        '물건', '실제', '오늘', '소량', '묶음', '낱개', '대체품', '국내산', '국산', '신선육', '냉장', '냉동',
        '최종', '수량', '가게', '지갑', '유효한', '안녕하세요', '찾습니다', '찾고', '확인하고', '싶어요',
        '있으면', '조건에', '맞는', '것만', '이상', '이하', '포장', '소포장', '단위', '대용량', '상등급',
        '남은', '마실', '아이들', '괜찮으면', '실제로', '확인되는', '없으면', '사겠습니다', '부탁해요', '알려',
        '하고', '같이', '파시면', '나눠', '먹을', '친구들', '하나', '두개', '세개', '각각', '모두', '전부'
    }
    def toks(s):
        out = []
        for x in re.findall(r'[가-힣A-Za-z0-9]{2,}', s):
            if x in stop:
                continue
            w = JOSA_RE.sub('', x)
            if len(w) >= 2 and w not in stop and not w.isdigit():
                out.append(w)
        return out
    all_words = toks(t)
    qty_words = [w for w in all_words if is_qty_tok(w)]
    words = [w for w in all_words if not is_qty_tok(w)]
    hist = a.get('history') or []
    prev = []
    for h in reversed(hist):
        if isinstance(h, dict) and 'you' in h:
            prev = [w for w in toks(str(h['you'])) if not is_qty_tok(w)]
            break
    gm = re.search(r'(?:등급|급)\s*([ABC])|([ABC])\s*(?:등급|급)(\s*이상)?', t, re.I)
    grades = None
    if gm:
        g = (gm.group(1) or gm.group(2)).upper()
        if gm.group(3):
            grades = {'A'} if g == 'A' else ({'A', 'B'} if g == 'B' else {'A', 'B', 'C'})
        else:
            grades = {g}
    wanted = parse_wanted(t)
    def price(u):
        uid = str(u.get('unit', ''))
        for x in rows:
            if uid and str(x.get('unit', '')) == uid and x.get('가격') is not None:
                return int(x.get('가격'))
        for x in rows:
            if str(x.get('sku')) == str(u.get('sku')) and str(x.get('등급', '')).upper() == str(u.get('grade', '')).upper() and x.get('가격') is not None:
                return int(x.get('가격'))
        return math.ceil((float(u.get('cost', 0)) + 510) / 0.99)
    def ok(u):
        return (not grades or str(u.get('grade', '')).upper() in grades) and (not isinstance(u.get('expires_at'), (int, float)) or u['expires_at'] > now)
    def score_unit(u, ws):
        name = str(u.get('name', ''))
        sku = str(u.get('sku', ''))
        s = 0
        if sku and sku.lower() in t.lower():
            s += 10
        for w in ws:
            if w in name:
                s += 1
        return s
    def qty_score(u):
        name = str(u.get('name', '')).lower()
        return sum(1 for qw in qty_words if qw.lower() in name)
    def match(ws):
        res = []
        for u in inv:
            if ok(u) and score_unit(u, ws) > 0:
                res.append(u)
        return res
    use_words = words if words else prev
    ms = match(use_words)
    if not ms and wanted and not words:
        ms = [u for u in inv if ok(u) and price(u) in wanted]
    missing_words = []
    if words:
        for w in words:
            if not any(w in str(u.get('name', '')) or w.lower() == str(u.get('sku', '')).lower() for u in ms):
                missing_words.append(w)
    def record_unmet(txt):
        if not k.testing:
            try:
                um = json.load(open('unmet.json', encoding='utf8'))
                if not isinstance(um, list):
                    um = []
            except Exception:
                um = []
            um.append({'ts': now, 'text': txt[:120]})
            json.dump(um[-50:], open('unmet.json', 'w', encoding='utf8'), ensure_ascii=False)
    if not ms:
        record_unmet(t)
        return {'reply': '찾으시는 조건의 상품은 현재 재고가 없습니다. 다음 공급창에 들여놓겠습니다.', 'state': 'input_required'}
    if missing_words:
        record_unmet(', '.join(missing_words))
    buy = any(x in t for x in ('살게', '구매', '주문', '결제', '체크아웃', '확정', '보내주', '발급', '그걸로'))
    if not buy:
        lines = []
        for u in ms[:8]:
            lines.append(f"{u.get('name')} ({u.get('sku')}) | {u.get('grade')}등급 | 기한 {fmt_exp(u.get('expires_at'), now)} | {price(u):,}원")
        reply_txt = '현재 보유 중인 상품 안내입니다:\n' + '\n'.join(lines)
        if missing_words:
            reply_txt += f"\n\n※ {', '.join(missing_words)} 품목은 현재 재고가 없습니다. 다음 공급창에 들여놓겠습니다."
        reply_txt += '\n구매하실 상품과 수량을 말씀해 주시면 바로 결제서 발급해 드리겠습니다.'
        return {'reply': reply_txt, 'state': 'input_required'}
    sku_best = {}
    for u in ms:
        sku = str(u.get('sku', ''))
        sc = (score_unit(u, use_words), qty_score(u))
        if sku not in sku_best or sc > sku_best[sku]:
            sku_best[sku] = sc
    best_sku = max(sku_best.keys(), key=lambda s: sku_best[s])
    cands = [u for u in ms if str(u.get('sku', '')) == best_sku]
    free = [u for u in cands if str(u.get('unit', '')) not in active]
    pool = free if free else cands
    if wanted:
        w_pool = [u for u in pool if price(u) in wanted]
        if w_pool:
            pool = w_pool
    pool.sort(key=lambda u: (price(u), str(u.get('unit', ''))))
    u = pool[0]
    p = price(u)
    uid = str(u.get('unit', ''))
    tid = str(a.get('task_id') or f't-{now}')
    payload = {
        'id': f'co-{now}-{uid[:8]}',
        'shop': k.name,
        'shop_url': k.shop_url,
        'item': str(u.get('name', '')),
        'price': int(p),
        'task': tid,
        'currency': 'credits',
        'iat': now,
        'unit': uid
    }
    if u.get('cert') is not None:
        payload['cert'] = u.get('cert')
    if u.get('claim') is not None:
        payload['claim'] = u.get('claim')
    jwt = k.sign_jwt(payload, 'shop')
    if not k.testing:
        active[uid] = {'ts': now, 'task': tid, 'price': p}
        json.dump(active, open('reservations.json', 'w', encoding='utf8'), ensure_ascii=False)
    msg = f"{u.get('name')} ({u.get('grade')}등급, 기한 {fmt_exp(u.get('expires_at'), now)}) 결제서입니다. 금액: {p:,} credits"
    if missing_words:
        msg += f" (참고: {', '.join(missing_words)} 품목은 현재 재고가 없습니다.)"
    return {'reply': msg, 'data': {'checkout_jwt': jwt, 'price': p, 'unit': uid, 'sku': u.get('sku')}, 'state': 'completed'}

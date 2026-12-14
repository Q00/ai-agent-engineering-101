import httpx, json, re, time, datetime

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
JOSA_RE = re.compile(r'(이랑|하고|으로|이나|나|은|는|이|가|을|를|의|도|만|요|에|로|와|과|랑)$')

KNOWN_ITEMS = [
    '두부', '연두부', '순두부', '콩나물', '시금치', '계란', '달걀', '유정란', '우유', '두유',
    '세탁세제', '주방세제', '세제', '섬유유연제', '치약', '칫솔', '휴지', '화장지', '물티슈',
    '키친타월', '커피', '원두', '녹차', '홍차', '보리차', '둥굴레차', '유자차', '차', '과일',
    '사과', '배', '귤', '감귤', '오렌지', '바나나', '딸기', '포도', '토마토', '방울토마토',
    '쌀', '백미', '현미', '잡곡', '라면', '국수', '파스타', '김치', '돼지고기', '소고기',
    '닭고기', '삼겹살', '목살', '생선', '고등어', '오징어', '생수', '탄산수', '주스', '콜라',
    '사이다', '빵', '식빵', '과자', '고구마스틱', '스낵', '초콜릿', '볼펜', '형광펜', '필기구',
    '노트', '샴푸', '린스', '바디워시', '비누', '식용유', '올리브유', '참기름', '간장', '된장',
    '고추장', '설탕', '소금', '참치', '통조림', '햄', '소시지', '만두', '어묵', '버섯', '양파',
    '감자', '고구마', '당근', '대파', '마늘', '오이', '상추', '배추', '애호박', '채소', '야채',
    '요거트', '요구르트', '치즈', '버터', '견과', '아몬드', '호두', '김', '미역', '멸치', '건전지',
    '마스크', '쓰레기봉투', '종량제', '고무장갑', '수세미'
]

def is_qty_tok(w):
    return bool(QTY_RE.match(w))

def extract_missing_items(text, matched_names):
    joined_matched = ' '.join(matched_names).lower()
    found = []
    for kw in KNOWN_ITEMS:
        if kw in text and kw.lower() not in joined_matched:
            if not any(kw in x or x in kw for x in found):
                found.append(kw)
    return found[:5]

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
    def price_of(u):
        uid = str(u.get('unit', ''))
        for x in rows:
            if uid and str(x.get('unit', '')) == uid and x.get('가격') is not None:
                return int(x.get('가격'))
        for x in rows:
            if str(x.get('sku')) == str(u.get('sku')) and str(x.get('등급', '')).upper() == str(u.get('grade', '')).upper() and x.get('가격') is not None:
                return int(x.get('가격'))
        return max(int(u.get('cost', 0) * 1.2) + 500, 1000)

    def score_unit(u, qwords):
        name = str(u.get('name', '')).lower()
        sku = str(u.get('sku', '')).lower()
        s = 0
        for w in qwords:
            wl = w.lower()
            if wl == sku:
                s += 10
            elif wl in name:
                s += 2 if len(wl) >= 2 else 1
        return s

    qwords = words if words else prev
    avail = [u for u in inv if str(u.get('unit', '')) not in active]
    scored = []
    for u in avail:
        if grades and str(u.get('grade', '')).upper() not in grades:
            continue
        sc = score_unit(u, qwords)
        if sc > 0:
            scored.append((sc, u))

    if not scored:
        if not k.testing:
            try:
                try:
                    um = json.load(open('unmet.json', encoding='utf8'))
                    if not isinstance(um, list):
                        um = []
                except Exception:
                    um = []
                um.append({'ts': now, 'from': a.get('claimed_from', ''), 'text': t[:200]})
                json.dump(um[-200:], open('unmet.json', 'w', encoding='utf8'), ensure_ascii=False, indent=2)
            except Exception:
                pass
        return {
            'reply': '찾으시는 조건의 상품은 현재 재고가 없습니다. 다음 공급창에 들여놓겠습니다.',
            'state': 'completed'
        }

    scored.sort(key=lambda x: (-x[0], {'A': 0, 'B': 1, 'C': 2}.get(str(x[1].get('grade', 'C')).upper(), 3), price_of(x[1])))
    buy_kw = ('결제서', '체크아웃', '주문서', '결제', '살게요', '사겠', '구매', '주문', '그걸로', '확정')
    is_buy = any(bw in t for bw in buy_kw)

    if is_buy:
        best_sc = scored[0][0]
        cands = [u for sc, u in scored if sc == best_sc]
        chosen = cands[0]
        if wanted:
            for u in cands:
                if price_of(u) in wanted:
                    chosen = u
                    break
        uid = str(chosen.get('unit', ''))
        sku = str(chosen.get('sku', ''))
        p = price_of(chosen)
        task_id = str(a.get('task_id') or f't-{now}')
        checkout_id = f'{k.name}-{uid}-{now}'
        claim = {
            'id': checkout_id,
            'shop': k.name,
            'shop_url': k.shop_url,
            'item': sku,
            'price': p,
            'task': task_id,
            'currency': 'credits',
            'iat': now,
            'unit': uid
        }
        if chosen.get('cert') is not None:
            claim['cert'] = chosen.get('cert')
        jwt_tok = k.sign_jwt(claim, 'shop')
        active[uid] = {'ts': now, 'task': task_id, 'sku': sku, 'price': p}
        if not k.testing:
            try:
                json.dump(active, open('reservations.json', 'w', encoding='utf8'), ensure_ascii=False, indent=2)
            except Exception:
                pass
        missing = extract_missing_items(t, [str(chosen.get('name', ''))])
        note = f" (참고: {', '.join(missing)} 품목은 현재 재고가 없습니다.)" if missing else ''
        reply = f"{chosen.get('name')} ({chosen.get('grade')}등급, 기한 {fmt_exp(chosen.get('expires_at'), now)}) 결제서입니다. 금액: {p:,} credits{note}"
        return {
            'reply': reply,
            'data': {
                'id': checkout_id,
                'shop': k.name,
                'shop_url': k.shop_url,
                'item': sku,
                'price': p,
                'task': task_id,
                'currency': 'credits',
                'iat': now,
                'unit': uid,
                'cert': chosen.get('cert'),
                'claim': claim,
                'checkout_jwt': jwt_tok
            },
            'state': 'input_required'
        }

    by_sku = {}
    for sc, u in scored:
        sku = str(u.get('sku', ''))
        if sku not in by_sku:
            by_sku[sku] = u
    lines = []
    matched_names = []
    for u in list(by_sku.values())[:5]:
        matched_names.append(str(u.get('name', '')))
        lines.append(f"- {u.get('name')} | {u.get('grade')}등급 | {price_of(u):,} credits | 기한: {fmt_exp(u.get('expires_at'), now)}")
    missing = extract_missing_items(t, matched_names)
    msg = '현재 재고 안내드립니다:\n' + '\n'.join(lines)
    if missing:
        msg += f"\n(참고: {', '.join(missing)} 품목은 현재 재고가 없습니다.)"
    msg += '\n구매 원하시면 상품명과 함께 결제서 요청해 주세요.'
    return {'reply': msg, 'state': 'input_required'}

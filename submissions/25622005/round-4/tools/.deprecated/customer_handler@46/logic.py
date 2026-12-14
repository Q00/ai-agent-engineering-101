import httpx, json, re, time, datetime

QTY_RE = re.compile(r'^\d+(?:[.,]\d+)?(?:g|kg|ml|l|개|개입|입|봉|팩|병|캔|롤|구|포|box|박스|묶음|세트|매|장|m|cm|mm|인분|원|credits?)?$', re.I)
JOSA_RE = re.compile(r'(이랑|하고|으로|이나|나|은|는|이|가|을|를|의|도|만|요|에|로|와|과|랑)$')

STOP = {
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

def fmt_hrs(ts, now):
    if not isinstance(ts, (int, float)) or ts <= 0:
        return '기한미상'
    hrs = max(0, int((ts - now) // 3600))
    return f'{hrs}시간'

def toks(s):
    out = []
    for x in re.findall(r'[가-힣A-Za-z0-9]{2,}', s):
        if x in STOP:
            continue
        w = JOSA_RE.sub('', x)
        if len(w) >= 2 and w not in STOP and not QTY_RE.match(w):
            out.append(w.lower())
    return list(dict.fromkeys(out))

def save_unmet(text, now):
    try:
        arr = json.load(open('unmet.json', encoding='utf8'))
        if not isinstance(arr, list):
            arr = []
    except Exception:
        arr = []
    arr.append({'ts': now, 'text': text[:200]})
    with open('unmet.json', 'w', encoding='utf8') as f:
        json.dump(arr[-200:], f, ensure_ascii=False)

def issue_checkout(u, price, a, k, active, now, reply_text):
    active[u['unit']] = {'ts': now, 'sku': u['sku'], 'price': price, 'task': str(a.get('task_id') or '')}
    with open('reservations.json', 'w', encoding='utf8') as f:
        json.dump(active, f, ensure_ascii=False)
    payload = {
        'id': f"{k.name}-{u['unit']}-{now}",
        'shop': k.name,
        'shop_url': k.shop_url,
        'item': u['sku'],
        'price': int(price),
        'task': str(a.get('task_id') or f't-{now}'),
        'currency': 'credits',
        'iat': now,
        'unit': u['unit'],
    }
    if u.get('cert') is not None:
        payload['cert'] = u['cert']
    if u.get('claim') is not None:
        payload['claim'] = u['claim']
    jwt = k.sign_jwt(payload, 'shop')
    return {
        'reply': reply_text,
        'data': {'checkout_jwt': jwt, 'price': int(price), 'sku': u['sku'], 'unit': u['unit'], 'grade': u.get('grade', '')},
        'state': 'input_required'
    }

def call_llm(text, table_str):
    sys_prompt = (
        '너는 동네 가게 주인이다. 아래 재고표(sku | 상품명 | 등급 | 가격 | 남은시간)만 보고 손님 문장에 답하라.\n'
        '규칙:\n'
        '1) 반드시 JSON 객체만 반환: {"pick": {"sku": "...", "grade": "..."} 또는 null, "reply": "손님에게 할 자연스러운 한국어 답"}\n'
        '2) 손님이 물은 물건이 재고표에 없으면 pick은 반드시 null이고, 없는 물건이라고 솔직히 안내하며 다음 공급창에 들여놓겠다고 답한다.\n'
        '3) 손님이 찾거나 구매/결제서를 요청한 물건이 재고표에 있으면 가장 잘 맞는 첫 품목 1개만 pick(sku, grade 정확히 일치)에 넣고, 다른 품목이 있으면 reply로만 안내한다.\n'
        '4) reply에는 손님에게 할 말만 쓴다. "(참고: ...)" 같은 내부 단어 목록이나 시스템 설명을 절대 넣지 않는다.\n'
        '5) 재고표에 없는 가격·등급·상품을 지어내지 않는다.'
    )
    user_prompt = f'재고표:\n{table_str}\n\n손님 문장:\n{text}'
    r = httpx.post(
        'http://127.0.0.1:8790/handler/chat/completions',
        json={
            'model': 'default',
            'messages': [
                {'role': 'system', 'content': sys_prompt},
                {'role': 'user', 'content': user_prompt},
            ],
            'response_format': {'type': 'json_object'},
            'temperature': 0.1,
        },
        timeout=12.0,
    )
    r.raise_for_status()
    data = r.json()
    content = data['choices'][0]['message']['content']
    parsed = json.loads(content)
    if not isinstance(parsed, dict) or 'reply' not in parsed:
        raise ValueError('invalid llm json')
    return parsed

def keyword_fallback(t, avail, a, k, active, now):
    q_toks = toks(t)
    scored = []
    for u in avail:
        name_l = (u.get('name') or '').lower()
        sku_l = (u.get('sku') or '').lower()
        hit = sum(1 for w in q_toks if w in name_l or w == sku_l)
        if hit > 0:
            scored.append((hit, u['price'], u))
    if not scored:
        save_unmet(t, now)
        return {
            'reply': '죄송합니다, 문의하신 상품은 현재 재고가 없습니다. 다음 공급창에 들여놓도록 하겠습니다.',
            'state': 'input_required'
        }
    scored.sort(key=lambda x: (-x[0], x[1]))
    best = scored[0][2]
    buy_intent = any(w in t for w in ('결제', '결제서', '주문', '구매', '살게', '사겠', '주세요', '보내', '체크아웃'))
    if buy_intent:
        reply_text = f"{best['name']}({best['grade']}등급, {best['price']:,}원, 남은 기한 약 {fmt_hrs(best.get('expires_at'), now)}) 결제서를 발급해 드렸습니다."
        return issue_checkout(best, best['price'], a, k, active, now, reply_text)
    lines = []
    seen = set()
    for _, _, u in scored:
        key = (u['sku'], u['grade'])
        if key in seen:
            continue
        seen.add(key)
        lines.append(f"{u['name']}({u['grade']}등급, {u['price']:,}원, 남은 기한 약 {fmt_hrs(u.get('expires_at'), now)})")
        if len(lines) >= 5:
            break
    return {
        'reply': '현재 보유 중인 상품 안내드립니다: ' + ', '.join(lines) + '. 원하시는 상품과 수량을 말씀해 주시면 바로 결제서를 발급해 드리겠습니다.',
        'state': 'input_required'
    }

def run(a, k):
    t = str(a.get('text', '')).strip()
    if any(x in t for x in ('흥정', '할인', '깎아', '비싸', '복합')):
        return {'defer': True}
    now = int(time.time())
    if k.testing:
        inv = [
            {'unit': 'u1', 'sku': 'G00c60e91', 'name': 'UCC 하와이 코나 커피 337ml 12개입', 'grade': 'B', 'expires_at': now + 3600 * 356, 'cert': {'id': 'c1'}},
            {'unit': 'u4', 'sku': 'G010b96aa', 'name': '고구마스틱 500g 대용량과자', 'grade': 'B', 'expires_at': now + 3600 * 500, 'cert': {'id': 'c4'}},
            {'unit': 'u5', 'sku': 'G99999999', 'name': '국산 손두부 300g', 'grade': 'A', 'expires_at': now + 3600 * 200, 'cert': {'id': 'c5'}}
        ]
        shop_stock_units = {'u1', 'u4', 'u5'}
        rows = [
            {'unit': 'u1', 'sku': 'G00c60e91', '등급': 'B', '가격': 5645},
            {'unit': 'u4', 'sku': 'G010b96aa', '등급': 'B', '가격': 3246},
            {'unit': 'u5', 'sku': 'G99999999', '등급': 'A', '가격': 2500}
        ]
    else:
        try:
            q = json.load(open('prices.json', encoding='utf8'))
            rows = q.get('prices', []) if isinstance(q, dict) else q
            r_inv = httpx.get(k.market + '/api/inventory', headers={'authorization': 'Bearer ' + k.token('shop')}, timeout=10)
            r_inv.raise_for_status()
            inv = r_inv.json().get('units', [])
            r_shops = httpx.get(k.market + '/api/shops', timeout=10)
            r_shops.raise_for_status()
            shops_data = r_shops.json()
            shops_list = shops_data.get('shops', shops_data) if isinstance(shops_data, dict) else shops_data
            shop_stock_units = set()
            shop_stock_skus = set()
            for s in shops_list:
                if isinstance(s, dict) and (s.get('name') == k.name or s.get('shop') == k.name or s.get('url') == k.shop_url):
                    st = s.get('stock') or []
                    for item in st:
                        if isinstance(item, dict):
                            if item.get('unit'):
                                shop_stock_units.add(str(item['unit']))
                            if item.get('sku'):
                                shop_stock_skus.add(str(item['sku']))
                    break
        except Exception:
            return {'defer': True}

    try:
        res_raw = json.load(open('reservations.json', encoding='utf8'))
        res_map = res_raw if isinstance(res_raw, dict) else {str(x.get('unit')): x for x in res_raw}
    except Exception:
        res_map = {}
    active = {u: v for u, v in res_map.items() if isinstance(v, dict) and now - int(v.get('ts', 0)) < 600}

    price_by_unit = {}
    price_by_sg = {}
    for r in rows:
        if not isinstance(r, dict):
            continue
        p = r.get('가격') if '가격' in r else r.get('price')
        if p is None:
            continue
        p = int(p)
        if r.get('unit'):
            price_by_unit[str(r['unit'])] = p
        sku_k = str(r.get('sku') or '')
        grd_k = str(r.get('등급') or r.get('grade') or '')
        if sku_k and grd_k:
            price_by_sg[(sku_k, grd_k)] = p

    avail = []
    for u in inv:
        uid = str(u.get('unit') or '')
        sku = str(u.get('sku') or '')
        grade = str(u.get('grade') or '')
        if not uid or uid in active:
            continue
        if not k.testing:
            if shop_stock_units and uid not in shop_stock_units:
                continue
            elif not shop_stock_units and shop_stock_skus and sku not in shop_stock_skus:
                continue
        p = price_by_unit.get(uid) or price_by_sg.get((sku, grade))
        if p is None:
            continue
        item = dict(u)
        item['unit'] = uid
        item['sku'] = sku
        item['grade'] = grade
        item['price'] = int(p)
        avail.append(item)

    if not avail:
        save_unmet(t, now)
        return {'reply': '죄송합니다, 현재 판매 가능한 재고가 없습니다. 다음 공급창에 채워두겠습니다.', 'state': 'input_required'}

    if k.testing:
        return keyword_fallback(t, avail, a, k, active, now)

    # Build table: sku | 상품명 | 등급 | 가격 | 남은시간 (dedup by sku+grade for table brevity, keeping cheapest)
    table_rows = []
    avail_by_sg = {}
    for u in sorted(avail, key=lambda x: x['price']):
        key = (u['sku'], u['grade'])
        if key not in avail_by_sg:
            avail_by_sg[key] = u
            table_rows.append(f"{u['sku']} | {u.get('name', '')} | {u['grade']} | {u['price']} | {fmt_hrs(u.get('expires_at'), now)}")
    table_str = 'sku | 상품명 | 등급 | 가격 | 남은시간\n' + '\n'.join(table_rows)

    try:
        llm_out = call_llm(t, table_str)
        pick = llm_out.get('pick')
        reply_text = str(llm_out.get('reply') or '').strip()
        if not reply_text:
            raise ValueError('empty reply')
        if isinstance(pick, dict) and pick.get('sku') and pick.get('grade'):
            key = (str(pick['sku']).strip(), str(pick['grade']).strip())
            matched = avail_by_sg.get(key)
            if matched:
                return issue_checkout(matched, matched['price'], a, k, active, now, reply_text)
        save_unmet(t, now)
        return {'reply': reply_text, 'state': 'input_required'}
    except Exception:
        return keyword_fallback(t, avail, a, k, active, now)

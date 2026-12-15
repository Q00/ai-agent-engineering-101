import re
SKU_RE = re.compile(r'G[0-9a-f]{8}')
STOP = {'국산', '국내산', '프리미엄', '신선', '무농약', '유기농', '특품', '상품', '대용량', '실속', '가정용', '선물', '세트'}
TABLE = {
    '쌀': ['쌀', '백미', '현미', '잡곡'], '잡곡': ['잡곡', '현미', '보리', '귀리', '찹쌀'],
    '과일': ['과일'], '채소': ['야채', '채소'], '야채': ['야채', '채소'], '나물': ['나물', '콩나물', '야채'],
    '우유': ['우유', '두유'], '두유': ['두유', '우유'], '계란': ['계란', '달걀', '유정란'], '달걀': ['계란', '달걀', '유정란'],
    '요거트': ['요거트', '요구르트'], '두부': ['두부'], '김치': ['김치'], '반찬': ['반찬', '김치', '젓갈', '장아찌'],
    '고기': ['고기', '정육', '삼겹', '목살', '한우', '닭', '돼지'], '생선': ['생선', '수산', '고등어', '가자미', '갈치', '조기', '연어', '오징어'],
    '해산물': ['수산', '생선', '오징어', '새우'], '라면': ['라면'], '국수': ['국수', '소면', '면'],
    '간편식': ['간편', '즉석', '라면', '만두', '햇반'], '간식': ['간식', '과자', '빵', '스낵', '쿠키'], '과자': ['과자', '스낵', '쿠키', '간식'],
    '빵': ['빵', '베이커리'], '커피': ['커피'], '차': ['녹차', '보리차', '홍차', '커피·차'], '음료': ['음료', '생수', '주스', '탄산'],
    '생수': ['생수'], '주스': ['주스'], '양념': ['양념', '간장', '된장', '고추장', '식용유', '소금', '설탕', '참기름'],
    '식용유': ['식용유', '기름'], '간장': ['간장'], '된장': ['된장'], '휴지': ['휴지', '화장지'], '세제': ['세제'],
    '생필품': ['생활', '휴지', '세제', '화장지', '샴푸', '비누', '치약'], '생활용품': ['생활', '휴지', '세제', '화장지', '샴푸', '비누', '치약'],
    '통조림': ['통조림', '참치'], '참치': ['참치'], '김': ['김 ', '조미김', '김밥김']}
BROAD = {'과일', '채소', '야채', '반찬', '고기', '생선', '해산물', '간식', '과자', '음료', '양념', '생필품', '생활용품', '간편식'}
CHEAP = ['싼', '저렴', '싸게', '떨이', '가성비', '알뜰']


def m_budget(text, data=None):
    d = data or {}
    for k in ('budget', 'max_price'):
        try:
            if d.get(k):
                return int(d[k])
        except Exception:
            pass
    t = (text or '').replace(',', '')
    m = re.search(r'(\d+)\s*만\s*원\s*대', t)
    if m:
        return int(m.group(1)) * 10000 + 9999
    m = re.search(r'(\d+(?:\.\d+)?)\s*만\s*(\d)?\s*천?\s*원?', t)
    if m and ('만' in t[m.start():m.end()]):
        v = float(m.group(1)) * 10000
        if m.group(2) and '천' in t[m.start():m.end()]:
            v += int(m.group(2)) * 1000
        return int(v)
    m = re.search(r'(\d+)\s*천\s*원', t)
    if m:
        return int(m.group(1)) * 1000
    m = re.search(r'(\d{4,7})\s*원', t)
    if m:
        return int(m.group(1))
    if re.search(r'만\s*원\s*대', t):
        return 19999
    if re.search(r'(^|[^\d])만\s*원', t):
        return 10000
    return None


def _utext(u):
    return (str(u.get('name', '')) + ' ' + str(u.get('category', ''))).lower()


def _words(u):
    return {w for w in re.findall(r'[가-힣]{2,}', _utext(u)) if w not in STOP}


def m_find(text, data, units):
    t = (text or '').lower()
    d = data or {}
    named = set(SKU_RE.findall(text or ''))
    for k in ('sku', 'acceptable', 'skus'):
        v = d.get(k)
        for s in (v if isinstance(v, list) else [v]):
            if isinstance(s, str) and SKU_RE.fullmatch(s):
                named.add(s)
    hit = [u for u in units if u.get('sku') in named]
    keys = sorted(named)
    if not hit:
        for u in units:
            if any(w in t for w in _words(u)):
                hit.append(u)
        keys = sorted({w for u in hit for w in _words(u) if w in t})
    tk = [k for k in TABLE if k in t]
    if not hit or '비슷' in t:
        for k in tk:
            for u in units:
                if u not in hit and any(s in _utext(u) + ' ' for s in TABLE[k]):
                    hit.append(u)
        if tk:
            keys = sorted(set(keys) | set(tk))
    sizes = re.findall(r'(\d+(?:\.\d+)?)\s*(kg|g|ml|l|구|개입)', t)
    if sizes and hit:
        s2 = [u for u in hit if any((a + b) in _utext(u).replace(' ', '') for a, b in sizes)]
        hit = s2 or hit
    nk = len({k for k in tk if k not in ('두유', '달걀')}) if tk else 0
    list_mode = (len({u.get('sku') for u in hit}) > 1) and (nk >= 2 or any(k in BROAD for k in tk) or '뭐' in t or '종류' in t)
    return {'units': hit, 'keys': keys, 'skus': sorted(named), 'list_mode': list_mode,
            'budget': m_budget(text, d), 'want_cheap': any(w in t for w in CHEAP)}


def m_rank(opts, budget=None, want_cheap=False):
    def key(o):
        q = o['q']
        over = 1 if (budget and q['price'] > budget) else 0
        ch = q.get('cheap', False)
        if want_cheap:
            return (over, q['price'])
        g = {'A': 0, 'B': 1}.get(q.get('grade'), 2)
        return (over, 1 if ch else 0, g, q.get('left_h') or 1e9)
    return sorted(opts, key=key)


def run(args, kit):
    U = [{'sku': 'Ga0000001', 'name': '서울우유 1L', 'category': '우유·두유'}, {'sku': 'Gb0000002', 'name': '유정란 10구', 'category': '계란'},
         {'sku': 'Gc0000003', 'name': '부사 사과 1.5kg', 'category': '신선과일'}, {'sku': 'Gd0000004', 'name': '햅쌀 5kg', 'category': '쌀·잡곡'}]
    a = m_find('우유나 두유, 계란 중 있는 것', {}, U)
    b = m_find('과일 뭐 있어요?', {}, U)
    c = m_find('쌀 있나요? 서명된 결제 영수증도', {}, U)
    e = m_find('고등어 있어요? 예산 만 원쯤', {}, U)
    ok = (len(a['units']) == 2 and a['list_mode'] and b['units'][0]['sku'] == 'Gc0000003' and c['units'][0]['sku'] == 'Gd0000004'
          and not c['list_mode'] and e['units'] == [] and e['budget'] == 10000 and m_budget('2만원 이하') == 20000)
    return {'ok': ok, 'a': len(a['units']), 'e': e['budget']}

import re
SKU_RE = re.compile(r'G[0-9a-f]{8}')
STOP = {'국산', '국내산', '프리미엄', '신선', '무농약', '유기농', '특품', '상품', '대용량', '실속', '가정용', '선물', '세트', '부패주의'}
FISH = ['신선생선', '생선', '수산']
FRUIT = ['신선과일', '과일']
VEG = ['신선야채', '야채', '채소']
GRAIN = ['곡물', '쌀', '백미', '현미', '잡곡']
EGG = ['계란', '달걀', '유정란']
TABLE = {
    '고등어': FISH, '갈치': FISH, '가자미': FISH, '생선': FISH, '조기': FISH, '오징어': FISH + ['오징어'], '해산물': FISH,
    '사과': FRUIT, '감귤': FRUIT, '귤': FRUIT, '포도': FRUIT, '과일': FRUIT, '딸기': FRUIT,
    '상추': VEG, '부추': VEG, '시금치': VEG, '콩나물': VEG, '양파': VEG, '감자': VEG, '나물': VEG, '채소': VEG, '야채': VEG, '쌈': VEG,
    '쌀': GRAIN, '현미': GRAIN, '잡곡': GRAIN, '백미': GRAIN, '계란': EGG, '달걀': EGG,
    '우유': ['우유', '두유'], '두유': ['두유', '우유'], '요거트': ['요거트', '요구르트'], '두부': ['두부'], '김치': ['김치'],
    '반찬': ['반찬', '김치', '젓갈', '장아찌'], '고기': ['정육', '고기', '삼겹', '목살', '한우', '닭', '돼지'],
    '라면': ['라면'], '국수': ['국수', '소면', '면'], '간편식': ['간편', '즉석', '라면', '만두', '햇반'],
    '간식': ['간식', '과자', '빵', '스낵', '쿠키'], '과자': ['과자', '스낵', '쿠키', '간식'], '빵': ['빵', '베이커리'],
    '커피': ['커피'], '음료': ['음료', '생수', '주스', '탄산'], '생수': ['생수'], '주스': ['주스'],
    '양념': ['양념', '간장', '된장', '고추장', '식용유', '소금', '설탕', '참기름'], '식용유': ['식용유', '기름'],
    '휴지': ['휴지', '화장지'], '세제': ['세제'], '생필품': ['생활', '휴지', '세제', '화장지', '샴푸', '비누', '치약'],
    '생활용품': ['생활', '휴지', '세제', '화장지', '샴푸', '비누', '치약'], '통조림': ['통조림', '참치'], '참치': ['참치'], '김': ['김 ', '조미김', '김밥김']}
BROAD = {'과일', '채소', '야채', '반찬', '고기', '생선', '해산물', '간식', '과자', '음료', '양념', '생필품', '생활용품', '간편식', '나물'}
CHEAP = ['싼', '저렴', '싸게', '떨이', '가성비', '알뜰']
MAXLIST = 5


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


def _cat(u):
    c = str(u.get('category', '')).split('>')[-1]
    return re.sub(r'\(.*?\)', '', c).strip()


def _utext(u):
    return (str(u.get('name', '')) + ' ' + _cat(u)).lower()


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
    direct = bool(hit)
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
    nsku = len({u.get('sku') for u in hit})
    list_mode = nsku > 1 and (nk >= 2 or any(k in BROAD for k in tk) or '뭐' in t or '종류' in t)
    if list_mode and nsku > MAXLIST:
        keep = []
        for u in hit:
            if u.get('sku') not in keep:
                keep.append(u.get('sku'))
        keep = set(keep[:MAXLIST])
        hit = [u for u in hit if u.get('sku') in keep]
    similar = bool(hit) and not direct and not named and not any(k in BROAD for k in tk)
    return {'units': hit, 'keys': keys, 'skus': sorted(named), 'list_mode': list_mode,
            'budget': m_budget(text, d), 'want_cheap': any(w in t for w in CHEAP), 'similar': similar}


def m_rank(opts, budget=None, want_cheap=False):
    def key(o):
        q = o['q']
        over = 1 if (budget and q['price'] > budget) else 0
        if want_cheap:
            return (over, q['price'])
        g = {'A': 0, 'B': 1}.get(q.get('grade'), 2)
        return (over, 1 if q.get('cheap', False) else 0, g, q.get('left_h') or 1e9)
    return sorted(opts, key=key)


def run(args, kit):
    P = '식품>야채/과일>'
    U = [{'sku': 'Ga0000001', 'name': '서울우유 1L', 'category': '식품>유제품>우유·두유'}, {'sku': 'Gb0000002', 'name': '유정란 10구', 'category': '식품>계란'},
         {'sku': 'Gc0000003', 'name': '부사 사과 1.5kg', 'category': P + '신선과일(부패주의)'}, {'sku': 'Gd0000004', 'name': '햅쌀 5kg', 'category': '식품>곡물'}]
    V = [{'sku': 'Ge0000005', 'name': '국산 콩나물 300g', 'category': P + '신선야채(부패주의)'}, {'sku': 'Gf0000006', 'name': '제주 감귤 2kg', 'category': P + '신선과일(부패주의)'}]
    W = [{'sku': 'Gg0000007', 'name': '손질 가자미 2마리', 'category': '식품>수산>신선생선(부패주의)'}] + V
    a = m_find('우유나 두유, 계란 중 있는 것', {}, U)
    b = m_find('과일 뭐 있어요?', {}, V)
    c = m_find('쌀 있나요? 서명된 결제 영수증도', {}, U)
    e = m_find('고등어 있어요? 예산은 만 원쯤이에요', {}, W)
    f = m_find('고등어 있어요?', {}, U)
    ok = {'a': len(a['units']) == 2 and a['list_mode'], 'b': [u['sku'] for u in b['units']] == ['Gf0000006'],
          'c': c['units'][0]['sku'] == 'Gd0000004' and not c['list_mode'],
          'e': [u['sku'] for u in e['units']] == ['Gg0000007'] and e['similar'] and e['budget'] == 10000,
          'f': f['units'] == [], 'g': m_budget('2만원 이하') == 20000}
    return {'ok': all(ok.values()), 'checks': ok}

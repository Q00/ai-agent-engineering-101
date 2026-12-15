import re
SKU_RE = re.compile(r'G[0-9a-f]{8}')
STOP = {'국산', '국내산', '프리미엄', '신선', '무농약', '유기농', '특품', '상품', '대용량', '실속', '가정용', '선물', '세트', '부패주의', '선물세트'}
FISH = ['신선생선', '생선', '수산']
FRUIT = ['신선과일', '과일']
VEG = ['신선야채', '야채', '채소']
GRAIN = ['곡물', '쌀', '백미', '현미', '잡곡']
EGG = ['계란', '달걀', '유정란']
LIFE = ['생활', '휴지', '세제', '화장지', '샴푸', '비누', '치약']
TABLE = {'고등어': FISH, '갈치': FISH, '가자미': FISH, '생선': FISH, '조기': FISH, '오징어': FISH + ['오징어'], '해산물': FISH,
 '사과': FRUIT, '감귤': FRUIT, '귤': FRUIT, '포도': FRUIT, '과일': FRUIT, '딸기': FRUIT,
 '상추': VEG, '부추': VEG, '시금치': VEG, '콩나물': VEG, '양파': VEG, '감자': VEG, '나물': VEG, '채소': VEG, '야채': VEG, '쌈': VEG,
 '쌀': GRAIN, '현미': GRAIN, '잡곡': GRAIN, '백미': GRAIN, '계란': EGG, '달걀': EGG,
 '우유': ['우유', '두유'], '두유': ['두유', '우유'], '요거트': ['요거트', '요구르트'], '두부': ['두부'], '김치': ['김치'],
 '반찬': ['반찬', '김치', '젓갈', '장아찌'], '고기': ['정육', '고기', '삼겹', '목살', '한우', '닭', '돼지'],
 '라면': ['라면'], '국수': ['국수', '소면', '면'], '간편식': ['간편', '즉석', '라면', '만두', '햇반'],
 '간식': ['간식', '과자', '빵', '스낵', '쿠키'], '과자': ['과자', '스낵', '쿠키', '간식'], '빵': ['빵', '베이커리'],
 '커피': ['커피'], '음료': ['음료', '생수', '주스', '탄산'], '생수': ['생수'], '주스': ['주스'],
 '양념': ['양념', '간장', '된장', '고추장', '식용유', '소금', '설탕', '참기름'], '식용유': ['식용유', '기름'],
 '휴지': ['휴지', '화장지'], '세제': ['세제'], '생필품': LIFE, '생활용품': LIFE,
 '통조림': ['통조림', '참치'], '참치': ['참치'], '김': ['김 ', '조미김', '김밥김']}
BROAD = {'과일', '채소', '야채', '반찬', '고기', '생선', '해산물', '간식', '과자', '음료', '양념', '생필품', '생활용품', '간편식', '나물'}
CHEAP = ['싼', '저렴', '싸게', '떨이', '가성비', '알뜰']
MAXLIST = 5
ONE = '쌀콩김빵떡귤배감무파꿀잼햄차죽면밥'
EX = {'배': ['배추', '배송', '배달'], '김': ['김치', '김장'], '감': ['감자', '감귤', '감사'], '무': ['무농약', '무라벨', '무료', '무첨가'],
 '콩': ['콩나물'], '쌀': ['쌀국수', '쌀과자'], '파': ['파프리카', '파스', '파이'], '차': ['차돌', '자동차'], '면': ['면도', '면봉'], '밥': ['밥솥']}
JOS = '이가은는을를도나랑하과와로의요좀만있없에'
_PREF = None
_CORE = []


def _strip(c, s):
    for w in EX.get(c, ()):
        s = s.replace(w, '_' * len(w))
    return s


def _solo(c, t):
    s = _strip(c, t)
    for i, ch in enumerate(s):
        if ch == c:
            p = s[i - 1] if i else ' '
            n = s[i + 1] if i + 1 < len(s) else ' '
            if not ('가' <= p <= '힣') and (n in JOS or not ('가' <= n <= '힣')):
                return True
    return False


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
    if m:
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


def _core_hit(nm):
    for w in _CORE:
        if len(w) == 1:
            if w in _strip(w, nm):
                return True
        elif w in nm:
            return True
    return False


def m_find(text, data, units):
    global _PREF, _CORE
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
    sol = [c for c in ONE if _solo(c, t)]
    if not hit:
        for u in units:
            nm = str(u.get('name', '')).lower()
            if any(w in t for w in _words(u)) or any(c in _strip(c, nm) for c in sol):
                hit.append(u)
        keys = sorted({w for u in hit for w in _words(u) if w in t} | (set(sol) if hit else set()))
    direct = bool(hit)
    tk = [k for k in TABLE if (_solo(k, t) if len(k) == 1 else k in t)]
    _CORE = [] if named else [k for k in tk if len(k) > 1] + sol
    if not hit or '비슷' in t:
        for k in tk:
            for u in units:
                if u not in hit and any(s in _utext(u) + ' ' for s in TABLE[k]):
                    hit.append(u)
        if tk:
            keys = sorted(set(keys) | set(tk))
    sizes = re.findall(r'(\d+(?:\.\d+)?)\s*(kg|g|ml|l|구|개입)', t)
    _PREF = '5kg' if ('쌀' in sol or '쌀' in tk) and not sizes else None
    if sizes and hit:
        s2 = [u for u in hit if any((a + b) in _utext(u).replace(' ', '') for a, b in sizes)]
        hit = s2 or hit
    if _CORE and any(_core_hit(str(u.get('name', '')).lower()) for u in hit):
        hit = sorted(hit, key=lambda u: 0 if _core_hit(str(u.get('name', '')).lower()) else 1)
    nk = len({k for k in tk if k not in ('두유', '달걀')})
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


def _ou(o):
    u = o.get('u') if isinstance(o, dict) else None
    if not isinstance(u, dict):
        u = o.get('unit') if isinstance(o, dict) else None
    return u if isinstance(u, dict) else {}


def m_rank(opts, budget=None, want_cheap=False):
    def key(o):
        try:
            q = o.get('q') or {}
            u = _ou(o)
            nm = str(u.get('name', '')).lower()
            c = 0 if (not _CORE or _core_hit(nm)) else 1
            p = q.get('price') or 0
            over = 1 if (budget and p > budget) else 0
            if want_cheap:
                return (c, over, p, 0, 0, 0)
            nm = nm.replace(' ', '')
            pr = 0 if (_PREF and _PREF in nm) else 1
            g = {'A': 0, 'B': 1}.get(q.get('grade') or u.get('grade'), 2)
            return (c, over, pr, 1 if q.get('cheap', False) else 0, g, q.get('left_h') or 1e9)
        except Exception:
            return (9, 0, 0, 0, 0, 0)
    return sorted(opts, key=key)


def run(args, kit):
    C = '식품>곡물>쌀'
    U = [{'unit': 'u2', 'sku': 'G00000002', 'name': '국산 현미 2kg', 'category': C, 'grade': 'A'}, {'unit': 'u3', 'sku': 'G00000003', 'name': '2026년 햅쌀 국산 백미 쌀 2kg', 'category': C, 'grade': 'A'},
         {'unit': 'u1', 'sku': 'G00000001', 'name': '2026년 햅쌀 씻어나온쌀 5kg', 'category': C, 'grade': 'B'}, {'unit': 'u4', 'sku': 'G00000004', 'name': '종가 포기김치 1kg', 'category': '식품>반찬>김치'},
         {'unit': 'u5', 'sku': 'G00000005', 'name': '광천 조미김 10봉', 'category': '식품>가공식품>김'}, {'unit': 'u6', 'sku': 'G00000006', 'name': '해남 배추 1포기', 'category': '식품>야채/과일>신선야채'},
         {'unit': 'u7', 'sku': 'G00000007', 'name': '신고배 3입', 'category': '식품>야채/과일>신선과일'},
         {'unit': 'u8', 'sku': 'G00000008', 'name': '상주 곶감약과 선물세트 30gx32개', 'category': '식품>간식>전통과자', 'grade': 'A'},
         {'unit': 'u9', 'sku': 'G00000009', 'name': '크라운 밤양갱 팥양갱 400g', 'category': '식품>간식>과자', 'grade': 'A'},
         {'unit': 'u10', 'sku': 'G0000000a', 'name': '맥심 커피믹스 100T', 'category': '식품>커피', 'grade': 'B'}]
    S = lambda r: {u['sku'][-1] for u in r['units']}
    r = m_find('쌀 있나요?', {}, U)
    assert S(r) == {'1', '3'} and not r['similar'], r
    o = m_rank([{'u': u, 'q': {'price': 9000, 'left_h': 100, 'cheap': False}} for u in r['units']], None, False)
    assert o[0]['u']['sku'] == 'G00000001', o
    t = '집에 쌀이 거의 떨어져서 가정용 쌀 2~5kg 소포장을 찾고 있어요. 지금 재고 있는 상품의 실제 판매 선물세트 말고요'
    r = m_find(t, {}, U)
    o = m_rank([{'u': u, 'q': {'price': 9000, 'grade': 'A'}} for u in r['units']])
    assert '쌀' in o[0]['u']['name'], o[0]
    r = m_find('혼자 먹을 소량 과자, 즉석조리식품, 커피 중 재고 확인', {}, U)
    o = m_rank([{'u': u, 'q': {'price': 3000, 'grade': 'A'}} for u in r['units']])
    assert '과자' in o[0]['u']['name'] or '커피' in o[0]['u']['name'], [x['u']['name'] for x in o]
    o = m_rank([{'u': U[0], 'q': {'price': 30000}}, {'u': U[3], 'q': {'price': 8000}}], 20000, False)
    assert o[0]['u']['unit'] == 'u4', o
    assert S(m_find('김 있어요?', {}, U)) == {'5'}
    assert S(m_find('배 있나요', {}, U)) == {'7'}
    assert S(m_find('배추 있나요', {}, U)) == {'6'}
    r = m_find('김치 있어요', {}, U)
    assert S(r) == {'4'} and not r['list_mode'], r
    assert m_budget('2만원 이하') == 20000
    return {'ok': True}

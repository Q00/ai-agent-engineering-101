import re
SKU_RE = re.compile(r'G[0-9a-f]{8}')
STOP = {'국산', '국내산', '프리미엄', '신선', '무농약', '유기농', '특품', '상품', '대용량', '실속', '가정용', '선물', '세트', '부패주의', '선물세트'}
MOD = STOP | {'칼집', '구이용', '구이', '찌개용', '국거리', '소량', '제철', '실제', '재고', '지금', '주말', '어머니', '무항생제', '난각번호', '손질', '냉장', '냉동', '직송', '등급', '소포장', '포장', '판매', '가격', '주문', '결제', '서명', '영수증', '방금', '남은', '기한', '소비기한', '오늘', '당일', '산지', '이상', '이하', '정도', '분량', '한두', '가족', '일반', '현재', '유통기한', '각각', '상태', '확인', '개입', '들이', '이내', '미만', '정품', '인증', '수확'}
FISH = ['신선생선', '생선', '수산']
FRUIT = ['신선과일', '과일']
VEG = ['신선야채', '야채', '채소']
GRAIN = ['곡물', '쌀', '백미', '현미', '잡곡']
EGG = ['계란', '달걀', '유정란']
LIFE = ['생활', '휴지', '티슈', '세제', '화장지', '샴푸', '비누', '치약']
MEAT = ['정육', '고기', '삼겹', '목살', '한우', '닭', '돼지', '한돈']
TABLE = {'고등어': FISH, '갈치': FISH, '가자미': FISH, '생선': FISH, '조기': FISH, '오징어': FISH + ['오징어'], '해산물': FISH,
 '사과': FRUIT, '감귤': FRUIT, '귤': FRUIT, '포도': FRUIT, '과일': FRUIT, '딸기': FRUIT,
 '상추': VEG, '부추': VEG, '시금치': VEG, '콩나물': VEG, '양파': VEG, '감자': VEG, '나물': VEG, '채소': VEG, '야채': VEG, '쌈': VEG,
 '쌀': GRAIN, '현미': GRAIN, '잡곡': GRAIN, '백미': GRAIN, '계란': EGG, '달걀': EGG,
 '우유': ['우유', '두유'], '두유': ['두유', '우유'], '요거트': ['요거트', '요구르트'], '두부': ['두부'], '김치': ['김치'],
 '반찬': ['반찬', '김치', '젓갈', '장아찌'], '고기': MEAT, '삼겹': MEAT, '목살': MEAT, '한돈': MEAT, '돼지': MEAT, '한우': MEAT, '소고기': MEAT,
 '라면': ['라면'], '국수': ['국수', '소면', '면'], '간편식': ['간편', '즉석', '라면', '만두', '햇반'],
 '간식': ['간식', '과자', '빵', '스낵', '쿠키'], '과자': ['과자', '스낵', '쿠키', '간식'], '빵': ['빵', '베이커리'],
 '커피': ['커피'], '음료': ['음료', '생수', '주스', '탄산'], '생수': ['생수'], '주스': ['주스'],
 '양념': ['양념', '간장', '된장', '고추장', '식용유', '소금', '설탕', '참기름'], '식용유': ['식용유', '기름'],
 '휴지': ['휴지', '화장지', '티슈'], '세제': ['세제'], '생필품': LIFE, '생활용품': LIFE,
 '통조림': ['통조림', '참치'], '참치': ['참치'], '김': ['김 ', '조미김', '김밥김']}
BROAD = {'과일', '채소', '야채', '반찬', '고기', '생선', '해산물', '간식', '과자', '음료', '양념', '생필품', '생활용품', '간편식', '나물'}
CHEAP = ['싼', '저렴', '싸게', '떨이', '가성비', '알뜰']
MAXLIST = 5
ONE = '쌀콩김빵떡귤배감무파꿀잼햄차죽면밥'
EX = {'배': ['배추', '배송', '배달'], '김': ['김치', '김장'], '감': ['감자', '감귤', '감사'], '무': ['무농약', '무라벨', '무료', '무첨가', '무항생제'],
 '콩': ['콩나물'], '쌀': ['쌀국수', '쌀과자'], '파': ['파프리카', '파스', '파이'], '차': ['차돌', '자동차'], '면': ['면도', '면봉'], '밥': ['밥솥']}
JOS = '이가은는을를도나랑하과와로의요좀만있없에'
CTX = r'[가-힣]{0,2}\s*(곁들|어울리|같이 먹|같이 마실|함께)'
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


def _has(w, t):
    return re.search(re.escape(w) + '(?!용)', t) is not None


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
    return {w for w in re.findall(r'[가-힣]{2,}', _utext(u)) if w not in MOD}


def _nwords(u):
    return {w for w in re.findall(r'[가-힣]{2,}', str(u.get('name', '')).lower()) if w not in MOD}


def _core_hit(nm, ws=None):
    for w in (_CORE if ws is None else ws):
        if len(w) == 1:
            if w in _strip(w, nm):
                return True
        elif w in nm:
            return True
    return False


def _crank(nm):
    if not _CORE:
        return 0
    sp = [w for w in _CORE if w not in BROAD]
    if sp and _core_hit(nm, sp):
        return 0
    return 1 if _core_hit(nm) else 2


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
    nw = set()
    byname = bool(hit)
    conly = []
    if not hit:
        ks = set()
        for u in units:
            nm = str(u.get('name', '')).lower()
            a = {w for w in _words(u) if _has(w, t)}
            na = a & _nwords(u)
            b = [c for c in sol if c in _strip(c, nm)]
            if named and not (na or b):
                if a:
                    conly.append(u)
                continue
            if a or b:
                hit.append(u)
                ks |= a | set(b)
                nw |= na
        keys = sorted(ks)
    direct = bool(hit)
    tk = [k for k in TABLE if (_solo(k, t) if len(k) == 1 else _has(k, t))]
    ctx = {w for w in (set(tk) | nw) if len(w) > 1 and re.search(re.escape(w) + CTX, t)}
    _CORE = [] if byname else sorted(({k for k in tk if len(k) > 1} | nw) - ctx) + sol
    if not hit or '비슷' in t:
        for u in conly:
            if u not in hit:
                hit.append(u)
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
    if _CORE and hit:
        hit = sorted(hit, key=lambda u: _crank(str(u.get('name', '')).lower()))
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
    if named and not byname and hit and not direct:
        similar = True
    miss = []
    if _CORE and hit and not byname:
        sp = [w for w in _CORE if w not in BROAD]
        nms = [str(u.get('name', '')).lower() for u in hit]
        miss = [w for w in sp if not any(_core_hit(n, [w]) for n in nms)]
        if sp and len(miss) == len(sp):
            similar = True
    return {'units': hit, 'keys': keys, 'skus': sorted(named), 'list_mode': list_mode,
            'budget': m_budget(text, d), 'want_cheap': any(w in t for w in CHEAP), 'similar': similar, 'miss': miss}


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
            c = _crank(nm)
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


U0 = [{'unit': 'u1', 'sku': 'G00000001', 'name': '2026년 햅쌀 씻어나온쌀 5kg', 'category': '식품>곡물>쌀', 'grade': 'B'},
      {'unit': 'u3', 'sku': 'G00000003', 'name': '샘표 꽃게 토장찌개양념 450g', 'category': '식품>찌개/탕류/장류', 'grade': 'A'},
      {'unit': 'u5', 'sku': 'G00000005', 'name': '한계란 난각번호 1번 계란 15구', 'category': '식품>계란', 'grade': 'A'},
      {'unit': 'u6', 'sku': 'G00000006', 'name': '당일수확 GAP인증 쌈채소 모듬 4종', 'category': '식품>신선야채', 'grade': 'A'},
      {'unit': 'u7', 'sku': 'G00000007', 'name': '국내산 양배추 5kg이상/ 섬유소가 풍부', 'category': '식품>신선야채', 'grade': 'B'},
      {'unit': 'u4', 'sku': 'G00000004', 'name': '무농약 국산 콩나물 300g', 'category': '식품>신선야채', 'grade': 'C'},
      {'unit': 'u8', 'sku': 'G00000008', 'name': '한상궁김치 총각김치 2kg', 'category': '식품>김치', 'grade': 'C'},
      {'unit': 'u9', 'sku': 'G00000009', 'name': '자반고등어 2손', 'category': '식품>신선생선', 'grade': 'B'},
      {'unit': 'u10', 'sku': 'G0000000a', 'name': '동서 둥굴레차 50T 60g', 'category': '식품>커피/차', 'grade': 'A'}]


def run(args, kit):
    R = lambda r: m_rank([{'u': u, 'q': {'price': 5000, 'grade': u['grade']}} for u in r['units']])
    assert R(m_find('쌀 있나요?', {}, U0))[0]['u']['sku'] == 'G00000001'
    r = m_find('오늘 찌개용 두부 B등급 이상 한 팩(한두 끼 분량)과 손질 고등어나 자반고등어 재고 있나요?', {}, U0)
    assert R(r)[0]['u']['sku'] == 'G00000009', r
    r = m_find('집밥용 채소와 김치, 생선 재고를 알아보고 있어요. 콩나물이나 다른 신선 채소가 있으면 실제 등급', {}, U0)
    assert R(r)[0]['u']['sku'] == 'G00000004', [u['sku'] for u in r['units']]
    r = m_find('커피랑 곁들일 우유를 찾고 있어요. 소화가잘되는우유 오리지널 190ml 24팩 재고가 있나요?', {}, U0)
    assert r['similar'] or not r['units'], r
    r = m_find('오늘 실제 재고 중 상추·쌈채소·토마토 같은 채소와 두부 300g', {}, U0)
    assert R(r)[0]['u']['sku'] == 'G00000006', [u['sku'] for u in r['units']]
    r = m_find('두부 300g과 콩나물 1kg이 필요합니다', {}, U0)
    assert R(r)[0]['u']['sku'] == 'G00000004' and not r['similar'], r
    return {'ok': True, 'core': _CORE}

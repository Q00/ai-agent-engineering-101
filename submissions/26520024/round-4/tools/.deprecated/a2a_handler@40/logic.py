import json, re, time, uuid, base64, os
from email.utils import parsedate_to_datetime
import httpx

RES_SECONDS = 600  # v39: hold stays 600 s of market time; no evidence a checkout stops being payable sooner
import threading
_TL = threading.local()
MIN_LEFT = 6 * 3600
MIN_SIGN = 1800
GRADE_RANK = {'A': 0, 'B': 1, 'C': 2, 'D': 3}
HAGGLE = ('비싸', '깎', '할인', '싸게', '에누리', '디씨')
PUSH = re.compile(r'(?:^|[\s,])더(?:요|\s|$|[?!.~,])|조금만|에이')
GOOD_HOURS = 48
ACCEPT = ('살게요', '살께요', '사겠', '주세요', '결제', '좋아요', '좋습니다', '그걸로', '할게요', '오케이', '콜')
ACCEPT_NE = re.compile(r'^\s*네+(?:[\s,.!~]|$)')
REFUND = ('환불', '결제했', '결제 했', '돈 보냈', '송금했', '정산', '못 받', '안 왔', '결제 오류', '결제가 안', '돈만')
GREET = ('안녕', '반갑', '수고', '감사', '고맙', '실례', '여보세요')
PARTICLES = ('있습니까', '있어요', '있나요', '있음', '있니', '주세요', '살게요', '팔아요', '파나요', '이요', '에요', '예요', '은', '는', '이', '가', '을', '를', '도', '요', '좀', '에서', '에', '만')
STOP = {'안녕하세요', '안녕', '혹시', '얼마', '얼마예요', '얼마에', '가격', '구매', '사고', '싶어요', '있어요', '있나요', '주세요', '감사합니다', '좋아요', '그럼', '그거', '이거', '저거', '크레딧', '할인', '깎아', '깎아주세요', '싸게', '해주세요', '가능', '가능해요', '어때요', '어때', '정가', '등급', '유통기한', '남은', '얼마나', '시간', '배송', '결제', '주문', '할게요', '살게요', '오케이', '좋습니다', '네고', '그냥', '조금', '진짜', '오늘', '지금', '저녁', '아침', '점심', '내일', '반갑습니다', '수고하세요', '추천', '추천해', '뭐', '뭐가', '상품', '물건', '메뉴', '목록', '재고', '저기', '저기요', '사장님', '여기', '거기', '하나', '부탁', '부탁해요', '있으면', '파는', '계세요', '하세요', '돼요', '되나요', '되요', '안돼요', '그걸로', '결제할게', '할게', '살게', '네네', '좋네', '먹을', '것'}
UNIT_AFTER = re.compile(r'\s*(kg|g|ml|l|구|개|팩|입|매|%|시간|등급|h|번|봉|병|박스|인분|종|년|키로|그램|일)', re.I)
VAGUE = ('뭐 있', '뭐가 있', '추천', '반찬거리', '저녁거리', '찬거리', '장 보', '구경', '뭐 팔', '메뉴')
SIDE_WORDS = ('반찬거리', '저녁거리', '찬거리')
STAPLES = ['김치', '쌀', '현미', '계란', '우유', '생수', '장조림', '나물', '국밥', '라면', '간장', '견과', '커피']
SIDE_FIRST = ['김치', '장조림', '나물', '국밥', '두부']
STOP |= {'반찬거리', '저녁거리', '찬거리', '사려는데', '사려고', '구경', '장보', '반찬', '있어', '팔아', '파세요'}
STOP |= {'더요', '에이', '조금만', '더', '안', '돼요', '안돼', '되죠', '돼', '줘요', '해줘요'}
STOP |= {'가족', '식사용', '식사', '찾습니다', '찾고', '찾아요', '판매', '정확한', '이름', '수량', '소비기한', '안내', '조건', '인증서', '모두', '일치하는', '가게', '지갑', '서명', '때만', '구매하겠습니다', '사겠습니다', '맞으면', '맞는', '사지', '않을게요', '이상인', '이상', '경우', '상품만', '판매하는'}
STOP |= {'실제', '부탁드립니다', '부탁드려요', '제품명', '제품', '최종', '품목', '품목만', '결제서', '결제서를', '보내주세요', '보내', '주시고', '주시면', '등급만', '등급만요', '등급이나', '체크아웃', '가격과', '정보'}
STOP |= {'하루', '이틀', '넉넉한', '넉넉하게', '신선한', '임박한', '짧으면', '기한', '사요', '걸로', '남은'}
TXRE = re.compile(r'0x[0-9a-fA-F]{64}')
CORE = re.compile(r'co-[0-9A-Za-z_-]{4,}')
_CACHE = {}


def read_json(name, default):
    try:
        with open(name, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


def write_json(name, obj):
    tmp = name + '.tmp'
    try:
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False)
            f.flush()
            try:
                os.fsync(f.fileno())
            except Exception:
                pass
        os.replace(tmp, name)
        return True
    except Exception:
        return False


def _get(kit, path, auth=False, timeout=6):
    h = {'authorization': 'Bearer ' + kit.token('shop')} if auth else {}
    return httpx.get(kit.market.rstrip('/') + path, headers=h, timeout=timeout)


def market_now(kit):
    c = _CACHE.get('off')
    if c and time.time() - c[1] < 30:
        return time.time() + c[0]
    n = None
    try:
        r = _get(kit, '/api/restock', timeout=4)
        if r.status_code == 200:
            v = r.json().get('now')
            if isinstance(v, (int, float)):
                n = float(v)
        if n is None and r.headers.get('date'):
            n = parsedate_to_datetime(r.headers.get('date')).timestamp()
    except Exception:
        n = None
    if n is not None:
        _CACHE['off'] = (n - time.time(), time.time())
    return n


def norm_units(body):
    raw = body.get('units') if isinstance(body, dict) else body
    if not isinstance(raw, list) and isinstance(body, dict):
        raw = body.get('inventory') or body.get('items') or []
    out = []
    for u in (raw if isinstance(raw, list) else []):
        if not isinstance(u, dict):
            continue
        uid = u.get('unit') or u.get('id') or u.get('unit_id')
        sku = u.get('sku') or u.get('item')
        if not uid or not sku:
            continue
        g = u.get('grade_now') or u.get('grade')
        if isinstance(g, dict):
            g = g.get('now') or g.get('grade')
        cert = u.get('cert')
        out.append({'unit': str(uid), 'sku': str(sku), 'name': str(u.get('name') or u.get('title') or ''),
                    'category': str(u.get('category') or ''), 'grade': (str(g).upper() if g else None),
                    'list_price': u.get('list_price'), 'expires_at': u.get('expires_at') or u.get('expires'),
                    'cert': cert if isinstance(cert, dict) else None})
    return out


def load_inventory(kit, max_age=20):
    c = _CACHE.get('inv')
    if c and time.time() - c[1] < max_age:
        return c[0]
    try:
        r = _get(kit, '/api/inventory', auth=True)
        if r.status_code != 200:
            return None
        units = norm_units(r.json())
    except Exception:
        return None
    _CACHE['inv'] = (units, time.time())
    return units


def sold_units(kit):
    c = _CACHE.get('sold')
    if c and time.time() - c[1] < 20:
        return c[0]
    s = set()
    try:
        r = _get(kit, '/api/ledger?after=-300', timeout=4)
        if r.status_code == 200:
            b = r.json()
            es = b if isinstance(b, list) else (b.get('entries') or b.get('ledger') or []) if isinstance(b, dict) else []
            for e in es if isinstance(es, list) else []:
                if isinstance(e, dict) and e.get('kind') == 'settle':
                    d = e.get('data') if isinstance(e.get('data'), dict) else e
                    uid = d.get('unit') or e.get('unit')
                    if uid:
                        s.add(str(uid))
    except Exception:
        pass
    _CACHE['sold'] = (s, time.time())
    return s


def load_catalog(kit):
    c = _CACHE.get('cat')
    if c and time.time() - c[1] < 600:
        return c[0]
    out = {}
    try:
        r = _get(kit, '/api/catalog', timeout=4)
        if r.status_code == 200:
            b = r.json()
            items = b if isinstance(b, list) else (b.get('items') or b.get('catalog') or b.get('skus') or []) if isinstance(b, dict) else []
            for e in items if isinstance(items, list) else []:
                if isinstance(e, dict) and (e.get('sku') or e.get('id')):
                    out[str(e.get('sku') or e.get('id'))] = {'name': str(e.get('name') or ''), 'category': str(e.get('category') or '')}
    except Exception:
        pass
    _CACHE['cat'] = (out, time.time())
    return out


def listed_shop_url(kit):
    c = _CACHE.get('url')
    if c and time.time() - c[1] < 300:
        return c[0]
    url = None
    try:
        r = _get(kit, '/api/shops', timeout=4)
        if r.status_code == 200:
            b = r.json()
            shops = b if isinstance(b, list) else (b.get('shops') or []) if isinstance(b, dict) else []
            me = str(kit.address('shop')).lower()
            for s in shops:
                if isinstance(s, dict) and (s.get('name') == kit.name or str(s.get('wallet') or '').lower() == me):
                    url = s.get('url') or s.get('shop_url') or s.get('card') or s.get('endpoint')
                    break
    except Exception:
        url = None
    _CACHE['url'] = (url, time.time())
    return url


def load_prices():
    p = read_json('prices.json', {})
    return p if isinstance(p, dict) else {}


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0:
        return None
    return int(v)


def grade_row(e, grade):
    rows = {}
    for k, v in (e or {}).items():
        if isinstance(k, str) and k.upper() in GRADE_RANK and isinstance(v, dict) and (_num(v.get('ask')) or _num(v.get('price'))):
            rows[k.upper()] = v
    if not rows:
        return None
    if not grade:
        return rows[max(rows, key=lambda g: GRADE_RANK.get(g, 9))]
    # v37: grade-exact; never a row of another grade
    return rows.get(grade)


LADDER = {'A': 0.77, 'B': 0.64, 'C': 0.52}


def ladder_pi(u):
    lp = _num((u or {}).get('list_price'))
    f = LADDER.get(str((u or {}).get('grade') or '').upper())
    if not lp or not f:
        return None
    ask = int(lp * f)
    fl = floor_of(ask)
    if ask <= fl:
        return None
    return ask, fl, None


def price_info(prices, sku, unit, grade=None):
    ask = floor = hmin = None
    g = str(grade).upper() if grade else None
    from_row = False
    by = prices.get('by_sku') if isinstance(prices.get('by_sku'), dict) else {}
    for src in (by, prices):
        e = src.get(sku)
        if isinstance(e, (int, float)) and not isinstance(e, bool):
            ask = ask or _num(e)
        elif isinstance(e, dict):
            us = e.get('units') if isinstance(e.get('units'), dict) else {}
            gr = grade_row(e, g)
            if gr is not None:
                cands = [gr]
                if ask is None:
                    from_row = True
            else:
                cands = []
                for d in (e.get(unit), us.get(unit)):
                    if isinstance(d, dict) and g and d.get('grade') and str(d.get('grade')).upper() != g:
                        continue
                    cands.append(d)
                cands.append(e)
            for d in cands:
                if isinstance(d, dict):
                    ask = ask or _num(d.get('ask')) or _num(d.get('price'))
                    floor = floor or _num(d.get('floor'))
                    hmin = hmin or _num(d.get('haggle_min'))
    if from_row and ask is not None and floor is None and floor_of(ask) < ask:
        floor = floor_of(ask)
    asks = prices.get('asks')
    if ask is None and isinstance(asks, dict):
        ask = _num(asks.get(sku))
    if ask is None or floor is None:
        return None
    if ask <= floor:
        return None
    return ask, floor, hmin


def floor_of(ask):
    return min(int(ask), int(ask) // 100 + 210 + 300)


def hm_of(ask, pi, u, now):
    ask = int(ask)
    if is_good(u, now):
        return ask
    f = pi[1] if pi and len(pi) > 1 else None
    h = pi[2] if pi and len(pi) > 2 else None
    return min(ask, max(f or 0, h or int(ask * 0.85), floor_of(ask)))


def is_good(u, now):
    if str((u or {}).get('grade') or '').upper() not in ('A', 'B'):
        return False
    exp = u.get('expires_at')
    if exp is None:
        return True
    try:
        return float(exp) - float(now) >= GOOD_HOURS * 3600
    except Exception:
        return False


def haggle_min(ask, u, now=None, pi=None):
    return hm_of(ask, pi, u, now)


def counter_value(text):
    val = None
    for m in re.finditer(r'\d[\d,]*(?:\.\d+)?', text):
        s = m.start()
        if s > 0 and re.match(r'[A-Za-z_\-]', text[s - 1]):
            continue
        rest = text[m.end():]
        if UNIT_AFTER.match(rest):
            continue
        try:
            v = float(m.group().replace(',', ''))
        except Exception:
            continue
        r2 = rest.lstrip()
        if r2.startswith('만'):
            v *= 10000
        elif r2.startswith('천'):
            v *= 1000
        if v >= 1:
            val = int(v)
    return val


ONE_SYL = set('쌀빵떡김차물무배감밤콩파귤')
QUAL = {'냉장', '냉동', '국산', '신선', '유기농', '한', '두', '세', '모', '개', '봉', '팩', '병', '통', '판', '박스', '세트', '킬로', '그램', '좀', '하나', '정도'}
PART2 = ('으로', '로') + PARTICLES + ('이랑', '랑', '하고', '이나', '와', '과', '의')
MEASURE = ('세트', '박스', '팩', '봉', '병', '통', '판', '개', '묶음')


FILLER = ('확인', '있', '없', '알려', '보여', '궁금', '어떻', '괜찮', '가능', '혹시', '그냥', '빨리')


def keywords(text):
    out = []
    for t in re.findall(r'[가-힣]+', text):
        if t in STOP or any(t.startswith(g) for g in GREET + FILLER):
            continue
        skip = False
        for _ in range(3):
            for p in PART2:
                if t.endswith(p) and len(t) > len(p) and (len(t) - len(p) >= 2 or t[:-len(p)] in ONE_SYL):
                    t = t[:-len(p)]
                    break
            if t in STOP:
                skip = True
                break
        if skip or t in STOP or t in QUAL or t in out or t.startswith(FILLER):
            continue
        if len(t) < 2 and t not in ONE_SYL:
            continue
        out.append(t)
    return out


def object_word(text, words):
    for m in re.finditer(r'([가-힣]{2,})(?:을|를)(?:\s|$)', text):
        w = m.group(1)
        if w in words and w not in STOP and not w.startswith(FILLER):
            return w
    return None


def grade_cond(text):
    ms = list(re.finditer(r'([ABCDabcd])\s*등급', text))
    if not ms:
        return None
    acc, excl = [], []
    for m in ms:
        g = m.group(1).upper()
        tail = text[m.end():m.end() + 14]
        if re.match(r'\s*(?:은|는|이|가)?\s*(?:말고|제외|빼고|싫|안\s*돼|아니)', tail):
            excl.append(g)
        else:
            acc.append(g)
    if acc and re.search(r'이상|만|이어야|조건|보다|이나|또는|혹은|까지', text[ms[0].end():]):
        return max(acc, key=lambda g: GRADE_RANK.get(g, 9))
    if excl and not acc:
        r = min(GRADE_RANK.get(g, 9) for g in excl) - 1
        if r < 0:
            return 'A'
        return [k for k, v in GRADE_RANK.items() if v == r][0]
    return None


def josa(w):
    c = w[-1] if w else ''
    if '가' <= c <= '힣' and (ord(c) - 0xAC00) % 28:
        return '은'
    return '는'


def match_skus(word, units, cats):
    # v37: matching by name and category only; no fixed SKU tables
    skus = []
    for u in units:
        if u['sku'] not in skus and (word in u['name'] or (u['category'] and word in u['category'])):
            skus.append(u['sku'])
    if not skus:
        for sku, e in cats.items():
            if sku not in skus and (word in e.get('name', '') or (e.get('category') and word in e['category'])):
                skus.append(sku)
                if len(skus) >= 3:
                    break
    return skus


SNACK = ('뻥튀기', '과자', '칩', '스낵', '프레첼', '샌드', '크래커', '와플')


def _follow_ok(name, j):
    if j >= len(name):
        return True
    a = name[j]
    if a.isdigit() or a in '/(,':
        return True
    if a == ' ':
        r = name[j + 1:]
        if not r or r[0].isdigit() or r[0] in '/(,':
            return True
        m = re.match(r'[가-힣]+', r)
        if m and m.group() in MEASURE:
            return True
    return False


def leaf_terms(cat):
    leaf = str(cat or '').split('>')[-1]
    leaf = re.sub(r'\([^)]*\)', '', leaf)
    return [t.strip() for t in leaf.split('/') if t.strip()]


def score_sku(w, name, cat):
    if not w:
        return 0
    name = str(name or '')
    s = 0
    i = name.find(w)
    while i >= 0:
        j = i + len(w)
        b = name[i - 1] if i > 0 else ' '
        if _follow_ok(name, j):
            s = max(s, 4 if '가' <= b <= '힣' else 5)
        else:
            s = max(s, 1)
        i = name.find(w, i + 1)
    if s and w in leaf_terms(cat):
        s += 4
    if s >= 4 and re.search(r'\d+(?:\.\d+)?\s*kg', name, re.I) and not any(k in name for k in SNACK):
        s += 1
    return s


def rank_skus(w, units, prices, now, res, cust, min_left=MIN_LEFT):
    out, seen = [], set()
    for x in units:
        sku = x['sku']
        if sku in seen:
            continue
        seen.add(sku)
        fu = free_units(units, sku, now, res, cust, min_left)
        if not fu:
            continue
        pi = price_info(prices, sku, fu[0]['unit'])
        if not pi:
            continue
        sc = score_sku(w, fu[0]['name'], fu[0]['category'])
        out.append((sc, sku, fu[0], pi, len(fu)))
    out.sort(key=lambda c: (-c[0], -c[4], -int(c[3][0])))
    return out


def cat_of(sku, units, cats):
    for u in units:
        if u['sku'] == sku and u['category']:
            return u['category']
    return (cats.get(sku) or {}).get('category') or None


def _holder(r):
    if not isinstance(r, dict):
        return None
    return r.get('claimed_from') or r.get('customer')


def live(r, now):
    try:
        if not isinstance(r, dict) or now is None:
            return False
        ra = r.get('reserved_at')
        if isinstance(ra, (int, float)) and not isinstance(ra, bool) and float(now) - float(ra) >= RES_SECONDS:
            return False
        return float(r.get('expires_at', r.get('reserved_until', 0))) > now
    except Exception:
        return False


def clean_res(res, now, stock):
    if not isinstance(res, dict):
        return {}
    return {k: v for k, v in res.items() if live(v, now) and (stock is None or k in stock)}


def usable(u, now, min_left=MIN_LEFT):
    if not u.get('grade'):
        return False
    exp = u.get('expires_at')
    if exp is None:
        return True
    try:
        return float(exp) - now >= min_left
    except Exception:
        return False


def _is_short(u, now):
    exp = u.get('expires_at')
    try:
        return exp is not None and float(exp) - now < MIN_LEFT
    except Exception:
        return True


def free_units(units, sku, now, res, cust, min_left=MIN_LEFT):
    out = [u for u in units if u['sku'] == sku and usable(u, now, min_left) and (not live(res.get(u['unit']), now) or _holder(res[u['unit']]) == cust)]
    out.sort(key=lambda u: (_is_short(u, now), GRADE_RANK.get(u['grade'], 9), float(u['expires_at']) if u.get('expires_at') is not None else 1e18))
    return out


def first_priced(skus, units, prices, now, res, cust):
    for sku in skus:
        for u in free_units(units, sku, now, res, cust):
            pi = price_info(prices, sku, u['unit'])
            if pi:
                return u, pi
            break
    return None, None


def pick_top(rk):
    s = rk[0][0]
    near = [c for c in rk if c[0] >= s]

    def lf(c):
        e = c[2].get('expires_at')
        try:
            return -float(e) if e is not None else -1e18
        except Exception:
            return 0
    near.sort(key=lambda c: (GRADE_RANK.get(c[2]['grade'], 9), lf(c)))
    return near[0]


def refund_path(text):
    tx = TXRE.search(text)
    co = CORE.search(text)
    if tx and co:
        return {'defer': True}
    if tx or co or any(k in text for k in REFUND):
        return {'reply': '불편을 드려 죄송합니다. 바로 확인해서 바로잡겠습니다. 주문번호(co-로 시작)와 결제 tx 해시(0x...)를 함께 알려 주세요. 개인키나 시드 문구는 절대 보내지 마세요.', 'state': 'input_required'}
    return None


def note_unmet(entry):
    try:
        if not isinstance(entry, dict):
            return False
        u = read_json('unmet.json', [])
        if not isinstance(u, list):
            u = []
        u.append(entry)
        return write_json('unmet.json', u[-300:])
    except Exception:
        return False


NONFOOD = ('냉장고', '세탁', '세제', '티슈', '휴지', '조명', '수건', '샴푸', '비누', '치약', '칫솔', '섬유유연제', '청소기', '전자레인지', '세탁기', '선풍기', '가전', '의류', '양말', '건전지', '충전기')
FOODCAT = ('식품', '음료', '김치', '반찬', '채소', '과일', '정육', '수산', '곡물', '쌀', '면', '과자', '유제품', '나물', '두부', '생수', '커피', '차', '간식', '빵', '육류', '계란')


def item_kind(word, cats):
    sku, cat = None, None
    for s, e in (cats or {}).items():
        if not isinstance(e, dict):
            continue
        if word and (word in str(e.get('name') or '') or word in leaf_terms(e.get('category'))):
            sku, cat = s, str(e.get('category') or '')
            break
    if cat:
        return ('food' if any(k in cat for k in FOODCAT) else 'goods'), sku
    if any(n in str(word or '') for n in NONFOOD):
        return 'goods', sku
    return 'food', sku


def decode_payload(jwt):
    try:
        p = str(jwt).split('.')[1]
        return json.loads(base64.urlsafe_b64decode(p + '=' * (-len(p) % 4)).decode('utf-8'))
    except Exception:
        return None


MAKER_WORDS = ('1+등급', '특등급', '최상급', '상등급', '프리미엄', '특품')


def maker_word(name):
    s = str(name or '')
    for w in MAKER_WORDS:
        if w in s:
            return w
    return None


def grade_note(u, now):
    full = short_name(u.get('name'), 400)
    mark = maker_word(full)
    if not mark:
        return full, ''
    if u.get('expires_at') is not None:
        basis = '남은 유통기한(%s) 기준' % life_str(float(u['expires_at']) - now)
    else:
        basis = '상품 상태 기준'
    return full, "상품명의 '%s'은 제조사의 품질 표기이고, 시장 등급 %s는 %s입니다." % (mark, u['grade'], basis)


def describe(u, price, now):
    name = short_name(u['name'])
    full, note = grade_note(u, now)
    if note:
        name = full
    elif str(u.get('grade') or '').upper() == 'C' and u.get('expires_at') is not None:
        note = '시장 등급은 남은 유통기한 기준입니다.'
    hrs = ''
    if u.get('expires_at') is not None:
        hrs = ', 남은 유통기한 %s' % life_str(float(u['expires_at']) - now)
    lp = _num(u.get('list_price'))
    pr = ('정가 %s → %s 크레딧' % (format(lp, ','), format(price, ','))) if lp else ('%s 크레딧' % format(price, ','))
    if note:
        return '%s (%s등급%s). %s %s' % (name, u['grade'], hrs, note, pr)
    return '%s (%s등급%s). %s' % (name, u['grade'], hrs, pr)


def same_offer(prev, msg):
    payload = prev.get('payload') if isinstance(prev.get('payload'), dict) else decode_payload(prev.get('checkout_jwt'))
    return {'reply': msg, 'data': {'checkout_jwt': prev.get('checkout_jwt'), 'checkout': payload}, 'state': 'completed'}


def _offer_inner(S, u, price, ask, floor, step, head, pi=None):
    kit, now, cust = S['kit'], S['now'], S['cust']
    fresh = load_inventory(kit, max_age=5) or []
    row = next((x for x in fresh if x.get('unit') == u['unit']), None)
    if row is None or u['unit'] in S['sold']:
        return {'defer': True}
    u = dict(u, grade=row.get('grade'), expires_at=row.get('expires_at'))
    if u.get('grade') not in ('A', 'B', 'C'):
        return {'defer': True}
    if not usable(u, now, S.get('min_left', MIN_LEFT)):
        return {'defer': True}
    live_pi = unit_price(u['sku'], u['unit'], u.get('grade'))
    if not live_pi:
        nm = short_name(u.get('name')) or '그 상품'
        return {'reply': '%s%s 지금은 없습니다.' % (nm, josa(nm)), 'state': 'input_required'}
    pi = live_pi
    ask = int(pi[0])
    if not step:
        price = ask
    floor = min(int(floor), ask)
    price = int(max(floor, pi[1], hm_of(ask, pi, u, now), min(int(price), int(ask))))
    if now is None:
        return {'defer': True}
    _res_lock()
    # v39: inventory re-read inside the lock (cache <= 5 s); the lock is released by offer()'s finally on every path
    fresh2 = load_inventory(kit, max_age=5)
    if fresh2 is None:
        _res_unlock()
        return {'defer': True}
    fresh = fresh2
    cur = clean_res(read_json('reservations.json', {}), now, {x.get('unit') for x in fresh if x.get('unit') not in S['sold']})
    r0 = cur.get(u['unit'])
    gone = not any(x.get('unit') == u['unit'] for x in fresh) or u['unit'] in S['sold']
    if gone or (live(r0, now) and _holder(r0) not in (None, cust)):
        alt = None
        for x in fresh:
            if x.get('sku') != u['sku'] or x.get('unit') == u['unit'] or x.get('unit') in S['sold']:
                continue
            rx = cur.get(x.get('unit'))
            if live(rx, now) and _holder(rx) not in (None, cust):
                continue
            if x.get('grade') not in ('A', 'B', 'C') or not usable(x, now, S.get('min_left', MIN_LEFT)):
                continue
            alt = x
            break
        if alt is None:
            _res_unlock()
            nm = short_name(u.get('name')) or '그 상품'
            return {'reply': '%s%s 지금은 없습니다.' % (nm, josa(nm)), 'state': 'completed'}
        u = dict(alt)
        api = unit_price(u['sku'], u['unit'], u.get('grade'))
        if not api:
            _res_unlock()
            nm = short_name(u.get('name')) or '그 상품'
            return {'reply': '%s%s 지금은 없습니다.' % (nm, josa(nm)), 'state': 'input_required'}
        if api:
            pi = api
            ask = int(api[0])
            floor = min(int(floor), ask)
            price = int(max(floor, api[1], hm_of(ask, api, u, now), min(int(price), ask) if step else ask))
    if not step:
        for k, rr in cur.items():
            if isinstance(rr, dict) and _holder(rr) == cust and rr.get('sku') == u['sku'] and rr.get('jwt') and live(rr, now):
                row2 = next((x for x in fresh if x.get('unit') == k), None)
                if row2 is None or k in S['sold']:
                    continue
                u2 = dict(u, unit=k, grade=row2.get('grade'), expires_at=row2.get('expires_at'))
                if not usable(u2, now, S.get('min_left', MIN_LEFT)):
                    continue
                ak = unit_price(u['sku'], k, row2.get('grade'))
                if not ak:
                    continue
                if not rr.get('step') and int(rr.get('price') or 0) != int(ak[0]):
                    u = u2
                    pi = ak
                    ask = int(ak[0])
                    floor = min(int(floor), ask)
                    price = int(max(floor, ak[1], hm_of(ask, ak, u2, now), ask))
                    break
                _res_unlock()
                pl = decode_payload(rr['jwt'])
                pz = int(rr.get('price') or (pl or {}).get('price') or price)
                return {'reply': '%s입니다. 첨부한 checkout으로 결제하시면 됩니다.' % describe(u2, pz, now), 'data': {'checkout_jwt': rr['jwt'], 'checkout': pl, 'grade': u2['grade'], 'hours_left': _hours_left(u2, now)}, 'state': 'completed'}
    of = owner_floor(u['sku'], u.get('grade'))
    if of and price < of:
        price = int(of)
    price = int(max(price, floor_of(price)))
    price = int(max(price, int(pi[1])))
    shop_url = listed_shop_url(kit) or kit.shop_url
    cid = 'co-' + uuid.uuid4().hex[:12]
    payload = {'id': cid, 'shop': kit.name, 'shop_url': shop_url, 'item': u['sku'], 'price': price,
               'task': 't-' + uuid.uuid4().hex, 'currency': 'credits', 'iat': int(now), 'unit': u['unit'],
               'claim': u['grade'], 'warranty_hours': 0}
    prev = S['prev']
    for k in list(cur):
        if k != u['unit'] and isinstance(cur[k], dict) and _holder(cur[k]) == cust:
            cur[k]['superseded_by'] = cid  # stays reserved: its JWT is still payable until it expires
    until = int(now) + RES_SECONDS
    # v35: the hold is written under reservations.lock BEFORE the checkout is signed
    cur[u['unit']] = {'unit': u['unit'], 'sku': u['sku'], 'reserved_until': until, 'expires_at': until, 'reserved_at': int(now), 'checkout': cid, 'context': S['ctx'], 'claimed_from': cust, 'jwt': None, 'price': price, 'step': int(step or 0), 'floor': int(floor)}
    if not write_json('reservations.json', cur):
        _res_unlock()
        return {'defer': True}
    jwt = kit.sign_jwt(payload, 'shop')
    cur[u['unit']]['jwt'] = jwt
    if not write_json('reservations.json', cur):
        _res_unlock()
        return {'defer': True}
    chk = read_json('reservations.json', {})
    _res_unlock()
    if not isinstance(chk, dict) or not isinstance(chk.get(u['unit']), dict) or chk[u['unit']].get('checkout') != cid:
        nm = short_name(u.get('name')) or '그 상품'
        return {'reply': '%s%s 지금은 없습니다.' % (nm, josa(nm)), 'state': 'completed'}
    cos = S['cos']
    if prev and prev.get('unit') == u['unit'] and prev.get('id') and prev.get('id') != cid:
        for c in cos:
            if isinstance(c, dict) and c.get('id') == prev.get('id'):
                c['superseded'] = True
                c['superseded_by'] = cid
                c['superseded_at'] = int(now)
    cos.append({'id': cid, 'context': S['ctx'], 'customer': cust, 'sku': u['sku'], 'unit': u['unit'], 'price': price, 'ask': int(ask), 'floor': int(floor), 'step': step, 'iat': int(now), 'reserved_until': until, 'checkout_jwt': jwt, 'payload': payload})
    write_json('checkouts.json', cos[-400:])
    custs = S['custs']
    custs[cust] = {'checkout': cid, 'sku': u['sku'], 'unit': u['unit'], 'price': price, 'ts': int(now)}
    if len(custs) > 500:
        custs = dict(sorted(custs.items(), key=lambda kv: (kv[1] or {}).get('ts', 0) if isinstance(kv[1], dict) else 0)[-500:])
    write_json('customers.json', custs)
    log = read_json('offers_log.json', [])
    if not isinstance(log, list):
        log = []
    log.append({'ts': int(now), 'context': S['ctx'], 'customer': cust, 'result': 'offer', 'checkout_jwt': jwt, 'detail': {'payload': payload, 'jwt': jwt}})
    write_json('offers_log.json', log[-200:])
    if step and (step >= 3 or price == floor):
        head = '%s 크레딧, 이게 마지막 가격입니다. ' % format(price, ',')
    elif step:
        head = '%s 크레딧까지 맞춰 드릴게요. ' % format(price, ',')
    reply = '%s%s입니다. 첨부한 checkout으로 결제하시면 됩니다.' % (head, describe(u, price, now))
    return {'reply': reply, 'data': {'checkout_jwt': jwt, 'checkout': payload, 'grade': u['grade'], 'hours_left': _hours_left(u, now)}, 'state': 'completed'}


def find_prev(cos, custs, cust, ctx):
    pid = (custs.get(cust) or {}).get('checkout') if isinstance(custs.get(cust), dict) else None
    if pid:
        for c in reversed(cos):
            if isinstance(c, dict) and c.get('id') == pid:
                return c
    for c in reversed(cos):
        if isinstance(c, dict) and (c.get('customer') == cust or (ctx and c.get('context') == ctx and not c.get('customer'))):
            return c
    return None


def run(args, kit):
    try:
        return _run(args or {}, kit)
    except Exception as e:
        _res_unlock()
        return {'defer': True, 'error': repr(e)[:300]}


def _res_lock():
    # v39: the lock handle is per thread, so one thread never releases another's lock
    _res_unlock()
    try:
        import fcntl
        f = open('reservations.lock', 'a')
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        _TL.lk = f
        return True
    except Exception:
        return False


def _res_unlock():
    _CACHE.pop('lk', None)
    f = getattr(_TL, 'lk', None)
    _TL.lk = None
    if f is None:
        return
    try:
        import fcntl
        fcntl.flock(f.fileno(), fcntl.LOCK_UN)
    except Exception:
        pass
    try:
        f.close()
    except Exception:
        pass


def _run(args, kit):
    text = str(args.get('text') or '')
    ctx = str(args.get('context_id') or args.get('task_id') or '')
    cust = str(args.get('claimed_from') or ctx or 'anon')
    if args.get('offer_sku'):
        return offer_mode(args, kit, ctx, cust)
    rf = refund_path(text)
    if rf:
        return rf
    if is_multi_ask(text):
        return {'defer': True}
    now = market_now(kit)
    units = load_inventory(kit)
    if now is None or units is None:
        return {'defer': True}
    sold = sold_units(kit) or set()
    units = [u for u in units if u['unit'] not in sold]
    stock = {u['unit'] for u in units}
    prices = load_prices()
    res = clean_res(read_json('reservations.json', {}), now, stock)
    cos = read_json('checkouts.json', [])
    if not isinstance(cos, list):
        cos = []
    custs = read_json('customers.json', {})
    if not isinstance(custs, dict):
        custs = {}
    prev = find_prev(cos, custs, cust, ctx)
    pu = prev.get('unit') if prev else None
    cond = fresh_cond(text)
    ml = max(cond or 0, MIN_SIGN)
    upv = next((x for x in units if x['unit'] == pu), None) if prev else None
    prev_live = bool(prev) and upv is not None and live(res.get(pu), now) and res[pu].get('checkout') == prev.get('id') and usable(upv, now, ml)
    if prev_live:
        # v38: a remembered unit must still be in the live inventory before its checkout is re-served
        fi = load_inventory(kit, max_age=5)
        if fi is not None and not any(x.get('unit') == pu for x in fi):
            prev_live = False
    S = {'kit': kit, 'now': now, 'cust': cust, 'ctx': ctx, 'cos': cos, 'custs': custs, 'prev': prev, 'sold': sold, 'min_left': ml}
    nm_w = nomap_word(text)
    if nm_w:
        its = stock_list(units, prices, now, res, cust, 5)
        rp = '%s%s 지금은 없습니다. 찾으시는 다른 물건이 있으면 말씀해 주세요.' % (nm_w, josa(nm_w))
        return {'reply': rp, 'state': 'input_required'}
    nw = noodle_word(text, units)
    if nw:
        ncands = []
        for nsku in noodle_skus(units):
            ncands.extend(free_units(units, nsku, now, res, cust, ml))
        for x in sorted(ncands, key=better_key):
            pi = price_info(prices, x['sku'], x['unit'])
            if pi:
                ask = int(pi[0])
                return offer(S, x, ask, ask, hm_of(ask, pi, x, now), 0, '%s%s 지금 없습니다. 같은 면 종류로 ' % (nw, josa(nw)), pi)
    cats = load_catalog(kit)
    words = keywords(text)
    asked, word, top, near, best = [], None, None, None, None
    for w in words:
        rk = rank_skus(w, units, prices, now, res, cust, ml)
        if rk and (best is None or rk[0][0] > best[1][0][0]):
            best = (w, rk)
    if best and best[1][0][0] >= 4:
        word, top = best[0], pick_top(best[1])
        asked = [top[1]]
    elif best and best[1][0][0] >= 1:
        word = best[0]
    elif words:
        word = words[0]
    if not top:
        sm = stock_match(text, units, prices, now, res, cust, ml)
        if sm:
            top = pick_top(sm)
            best = (None, sm)
            asked = [top[1]]
    if not top:
        held = None
        for w in words:
            rk0 = rank_skus(w, units, prices, now, {}, cust, ml)
            if rk0 and rk0[0][0] >= 4 and (held is None or rk0[0][0] > held[0][0]):
                held = rk0
        if held:
            nm0 = held[0][2]['name']
            if is_rice(nm0):
                alt = rice_alt(units, prices, now, res, cust, ml)
                gc0 = grade_cond(text)
                if alt and gc0 and GRADE_RANK.get(alt[2]['grade'], 9) > GRADE_RANK.get(gc0, 9):
                    alt = None
                if alt:
                    ask = int(alt[3][0])
                    an = short_name(nm0) or '찾으시는 쌀'
                    hd = '%s%s 지금은 없습니다. 같은 종류의 다른 쌀로는 ' % (an, josa(an))
                    return offer(S, alt[2], ask, ask, hm_of(ask, alt[3], alt[2], now), 0, hd, alt[3])
            nm = short_name(nm0) or '그 상품'
            # v38: no other item, no menu
            rp0 = '%s%s 지금은 없습니다.' % (nm, josa(nm))
            return {'reply': rp0, 'state': 'completed'}
    cw = catalog_word(text, cats) if cats else None
    if top and cw and not shares(cw, top[2], cats):
        top, asked = None, []
    if not top:
        ow = object_word(text, words)
        if ow:
            word = ow
        if cats:
            word = cw or particle_noun(text)
    if cond and not top:
        sb = None
        for w in words:
            rk = rank_skus(w, units, prices, now, res, cust, MIN_SIGN)
            if rk and rk[0][0] >= 4 and (sb is None or rk[0][0] > sb[0][0]):
                sb = rk
        if sb:
            u0 = pick_top(sb)[2]
            nm = short_name(u0['name']) or u0['sku']
            left = life_str(float(u0['expires_at']) - now) if u0.get('expires_at') is not None else '넉넉함'
            return {'reply': '지금 있는 것은 %s (%s등급, 남은 유통기한 %s)입니다. 말씀하신 기한 조건(%d시간 이상)에 맞지 않아 결제서는 드리지 않겠습니다. 조건에 맞는 물건이 들어오면 안내드리겠습니다.' % (nm, u0['grade'], left, cond // 3600), 'state': 'input_required'}
    hag = any(h in text for h in HAGGLE) or bool(PUSH.search(text))
    bid = counter_value(text)
    vague = any(v in text for v in VAGUE)
    acc = (any(a in text for a in ACCEPT) or bool(ACCEPT_NE.match(text))) and not vague
    if prev_live and (not asked or prev.get('sku') in asked):
        pprice = int(prev.get('price') or 0)
        u = next((x for x in units if x['unit'] == pu), None)
        if u and (hag or (bid is not None and bid < pprice)):
            pi = price_info(prices, u['sku'], pu)
            ask = int(prev.get('ask') or (pi[0] if pi else pprice))
            hm = hm_of(ask, pi, u, now)
            if hm >= ask or (u.get('grade') in ('A', 'B') and owner_ask(u['sku'], u.get('grade'))):
                nm = short_name(u['name']) or '이 상품'
                return same_offer(prev, '%s%s 상태가 좋은 상품이고 %s 크레딧은 정가에서 이미 내린 가격이라 더는 어렵습니다.' % (nm, josa(nm), format(ask, ',')))
            step = int(prev.get('step') or 0) + 1
            sp = int(ask * (0.95 if step == 1 else 0.90 if step == 2 else 0.85)) // 5 * 5
            sp = max(hm, min(sp, pprice))
            return offer(S, u, sp, ask, hm, step, '', pi)
        if u and (acc or asked):
            pi2 = unit_price(u['sku'], pu, u.get('grade'))
            if not prev.get('step') and pi2 and int(pi2[0]) != pprice:
                a2 = int(pi2[0])
                return offer(S, u, a2, a2, hm_of(a2, pi2, u, now), 0, '', pi2)
            return same_offer(prev, '네, %s %s 크레딧 결제서 드렸습니다. 이 결제서로 바로 결제(buy)하시면 됩니다.' % (short_name(u['name']) or u['sku'], format(int(prev.get('price') or 0), ',')))
    if cond and prev and not prev_live and (acc or hag) and not asked:
        for x in sorted(free_units(units, prev.get('sku'), now, res, cust, max(cond, MIN_SIGN)), key=better_key):
            pi = price_info(prices, x['sku'], x['unit'])
            if pi:
                ask = int(pi[0])
                return offer(S, x, ask, ask, hm_of(ask, pi, x, now), 0, '', pi)
            break
        if upv is not None:
            nm = short_name(upv['name']) or upv['sku']
            left = life_str(float(upv['expires_at']) - now) if upv.get('expires_at') is not None else '넉넉함'
            return {'reply': '말씀드린 %s (%s등급)은 남은 유통기한 %s라 말씀하신 기한 조건(%d시간 이상)에 맞지 않아 결제서는 드리지 않겠습니다. 조건에 맞는 물건이 들어오면 안내드리겠습니다.' % (nm, upv['grade'], left, cond // 3600), 'state': 'input_required'}
    if acc and not hag and not asked and prev and not prev_live:
        pl0 = prev.get('payload') if isinstance(prev.get('payload'), dict) else (decode_payload(prev.get('checkout_jwt')) or {})
        pg = str(pl0.get('claim') or '').upper() if isinstance(pl0, dict) else ''
        for x in sorted(free_units(units, prev.get('sku'), now, res, cust, ml if cond else MIN_LEFT), key=lambda x: (x['unit'] != pu, better_key(x))):
            if pg in GRADE_RANK and GRADE_RANK.get(x['grade'], 9) > GRADE_RANK[pg]:
                continue
            pi = price_info(prices, x['sku'], x['unit'])
            if pi:
                ask = int(pi[0])
                return offer(S, x, ask, ask, hm_of(ask, pi, x, now), 0, '', pi)
            break
        nmp = short_name(next((x['name'] for x in units if x['sku'] == prev.get('sku')), '')) or '그 상품'
        return {'reply': '%s%s 지금은 없습니다.' % (nmp, josa(nmp)), 'state': 'completed'}
    if not asked and not prev_live and hag:
        return {'reply': '어떤 상품을 말씀하시는지 알려 주세요. 상품 이름을 말씀해 주시면 바로 결제서를 드리겠습니다.', 'state': 'input_required'}
    gc = grade_cond(text) if top else None
    if top and gc and GRADE_RANK.get(top[2]['grade'], 9) > GRADE_RANK.get(gc, 9):
        alt = [c for c in best[1] if c[0] >= 4 and GRADE_RANK.get(c[2]['grade'], 9) <= GRADE_RANK.get(gc, 9)]
        if alt:
            top = pick_top(alt)
        else:
            nm = short_name(top[2]['name']) or '그 상품'
            return {'reply': '%s%s 지금은 없습니다.' % (nm, josa(nm)), 'state': 'completed'}
    rg = req_grade(text) if top else None
    if top and rg and top[2].get('grade') != rg:
        gu = [x for x in free_units(units, top[1], now, res, cust, ml) if x.get('grade') == rg]
        gp = unit_price(top[1], gu[0]['unit'], rg) if gu else None
        if gp:
            ga = int(gp[0])
            return offer(S, gu[0], ga, ga, hm_of(ga, gp, gu[0], now), 0, '', gp)
        ta = int(top[3][0])
        return offer(S, top[2], ta, ta, hm_of(ta, top[3], top[2], now), 0, '%s는 지금은 없습니다. ' % rg, top[3])
    if top:
        pk = choose_unit(text, args, top, units, prices, now, res, cust, ml)
        if pk:
            u0, pi0, hd0 = pk
            a0 = int(pi0[0])
            return offer(S, u0, a0, a0, hm_of(a0, pi0, u0, now), 0, hd0, pi0)
        ask = int(top[3][0])
        return offer(S, top[2], ask, ask, hm_of(ask, top[3], top[2], now), 0, '', top[3])
    side = any(v in text for v in SIDE_WORDS)
    fresh_inv = load_inventory(kit, max_age=0)
    if fresh_inv is not None:
        units = [u for u in fresh_inv if u['unit'] not in sold]
    its = staple_menu(units, prices, now, res, cust, side, n=5)
    if its:
        ask_line = '지금 이런 것들이 있습니다: %s. 어떤 걸로 드릴까요?' % ', '.join(its)
    else:
        ask_line = '지금은 바로 드릴 재고가 적습니다. 찾으시는 걸 말씀해 주세요.'
    if words and word and not hag and not any(v in text for v in VAGUE):
        kind, usku = item_kind(word, cats)
        reply = '%s%s 지금 없습니다.' % (word, josa(word))
        if kind == 'food':
            e = {'ts': int(now), 'from': cust, 'words': list(dict.fromkeys([word] + list(words)))}
            if usku:
                e['sku'] = usku
            note_unmet(e)
        sk = same_kind(word, units, prices, now, res, cust, cats)
        if sk:
            reply += ' 같은 종류로는 %s이 있습니다. 원하시면 말씀해 주세요.' % sk
        else:
            reply += ' ' + ask_line
    else:
        reply = ask_line
    return {'reply': reply, 'state': 'input_required'}


def short_name(name, n=24):
    s = re.sub(r'^\s*\[[^\]]*\]\s*', '', str(name or '')).strip()
    if len(s) <= n:
        return s
    cut = s[:n]
    if s[n] != ' ' and ' ' in cut:
        cut = cut[:cut.rfind(' ')]
    return cut.strip()


def life_str(sec):
    h = max(0.0, float(sec)) / 3600.0
    if h >= 48:
        return '약 %d일' % int(h // 24)
    return '약 %d시간' % int(h)


def staple_menu(units, prices, now, res, cust, side=False, n=5):
    ents, seen = [], set()
    for u in units:
        if u['sku'] in seen:
            continue
        seen.add(u['sku'])
        fu = sorted(free_units(units, u['sku'], now, res, cust), key=better_key)
        if not fu:
            continue
        pi = price_info(prices, u['sku'], fu[0]['unit'])
        if not pi or not menu_ok(fu[0], int(pi[0]), now):
            continue
        ents.append((u['sku'], fu[0], int(pi[0]), short_name(fu[0]['name'])))
    ents.sort(key=lambda e: better_key(e[1]))
    order = (SIDE_FIRST + [w for w in STAPLES if w not in SIDE_FIRST]) if side else STAPLES
    picked, leaves = [], set()

    def add(e):
        lf = str(e[1].get('category') or '').split('>')[-1].strip() or ('sku:' + e[0])
        if e in picked or lf in leaves or len(picked) >= n:
            return
        picked.append(e)
        leaves.add(lf)
    for w in order:
        for e in ents:
            if score_sku(w, e[3], '') >= 4:
                add(e)
    return ['%s (%s등급) %s 크레딧' % (e[3], e[1]['grade'], format(e[2], ',')) for e in picked]


def better_key(u):
    e = u.get('expires_at')
    try:
        lf = -float(e) if e is not None else -1e18
    except Exception:
        lf = 0
    return (GRADE_RANK.get(u.get('grade'), 9), lf)


def name_has_word(word, name):
    if not word:
        return False
    for t in re.findall(r'[가-힣A-Za-z0-9]+', short_name(name, 200)):
        if t.startswith(word):
            return True
    return False


def same_kind(word, units, prices, now, res, cust, cats):
    cands, seen = [], set()
    for u in units:
        if u['sku'] in seen:
            continue
        seen.add(u['sku'])
        if not name_has_word(word, u.get('name')):
            continue
        fu = sorted(free_units(units, u['sku'], now, res, cust), key=better_key)
        if not fu:
            continue
        pi = price_info(prices, u['sku'], fu[0]['unit'])
        if pi:
            cands.append((fu[0], int(pi[0])))
    if not cands:
        return None
    cands.sort(key=lambda c: better_key(c[0]))
    b, p = cands[0]
    return '%s (%s등급) %s 크레딧' % (short_name(b['name']), b['grade'], format(p, ','))


def fresh_cond(text):
    t = str(text or '')
    m = re.search(r'(\d+)\s*시간\s*(?:이상|넘게|넘는|이상인)', t)
    if m:
        return max(1, int(m.group(1))) * 3600
    m = re.search(r'(\d+)\s*일\s*(?:이상|넘게|넘는)', t)
    if m:
        return max(1, int(m.group(1))) * 86400
    if re.search(r'이틀\s*(?:이상|넘게|넘는)', t):
        return 48 * 3600
    if re.search(r'하루\s*(?:이상|넘게|넘는)', t):
        return 24 * 3600
    for k in ('기한 넉넉', '기한이 넉넉', '넉넉한', '신선한', '짧으면 사지', '짧으면 안', '임박한', '임박한 건'):
        if k in t:
            return 24 * 3600
    return None


MODS = set(QUAL) | {'찌개용', '가족', '소포장', '정식수입', '풀무원', '국산콩', '게임', '웹툰용', '교체', '고장', '오늘', '상등급', '무라벨', '대용량', '오리지널', '고급', '무농약', '유기농'}
JOSA = ('이나', '이랑', '으로', '에서', '과', '와', '나', '랑', '은', '는', '이', '가', '을', '를', '도', '만', '로', '에', '요')


def noun_forms(t):
    t = t.lower()
    out = [t]
    for p in JOSA:
        if t.endswith(p) and len(t) > len(p):
            r = t[:-len(p)]
            if (len(r) >= 2 or r in ONE_SYL) and r not in out:
                out.append(r)
    return out


def msg_tokens(text):
    return [noun_forms(t) for t in re.findall(r'[가-힣A-Za-z0-9]+', str(text or ''))]


def _skip(w):
    return w in STOP or w in MODS or (len(w) < 2 and w not in ONE_SYL) or w.startswith(FILLER) or any(w.startswith(g) for g in GREET)


def name_nouns(name):
    return [t for t in re.findall(r'[가-힣a-z0-9]+', short_name(name, 200).lower()) if len(t) >= 2 or t in ONE_SYL]


def stock_match(text, units, prices, now, res, cust, ml):
    mn = {f for fs in msg_tokens(text) for f in fs if f not in STOP}
    out, seen = [], set()
    for x in units:
        sku = x['sku']
        if sku in seen:
            continue
        seen.add(sku)
        fu = free_units(units, sku, now, res, cust, ml)
        if not fu:
            continue
        pi = price_info(prices, sku, fu[0]['unit'])
        if not pi:
            continue
        nn = name_nouns(fu[0]['name'])
        hit = [n for n in dict.fromkeys(nn) if n in mn]
        core = [n for n in hit if not _skip(n) and not re.search(r'\d', n)]
        heads = [n for n in nn if not _skip(n) and not re.search(r'\d', n)]
        if core and (len(hit) >= 2 or (heads and heads[-1] in core)):
            out.append((4 + len(hit), sku, fu[0], pi, len(fu)))
    out.sort(key=lambda c: (-c[0], -c[4]))
    return out


def cat2(c):
    p = [x.strip() for x in str(c or '').split('>')]
    return p[1] if len(p) > 1 else (p[0] or None)


def cat_nouns(cats):
    c = _CACHE.get('catn')
    if c and c[0] is cats:
        return c[1]
    s = {}
    for sku, e in (cats or {}).items():
        if not isinstance(e, dict):
            continue
        terms = name_nouns(e.get('name')) + [x.strip().lower() for x in re.split(r'[>/]', str(e.get('category') or '')) if x.strip()]
        for t in terms:
            s.setdefault(t, cat2(e.get('category')))
    _CACHE['catn'] = (cats, s)
    return s


def catalog_word(text, cats):
    cn = cat_nouns(cats)
    keys = list(cn)
    for fs in msg_tokens(text):
        for f in fs:
            if _skip(f) or re.search(r'\d', f):
                continue
            if f in cn or (len(f) >= 2 and any(k.endswith(f) for k in keys)):
                return f
    return None


def shares(cw, u, cats):
    if cw in str((u or {}).get('name') or '').lower():
        return True
    c = cat2((u or {}).get('category'))
    cn = cat_nouns(cats)
    w = cn.get(cw)
    if w is None:
        for k, v in cn.items():
            if k.endswith(cw):
                w = v
                break
    return bool(c and w and c == w)


def particle_noun(text):
    for fs in msg_tokens(text):
        for f in fs[1:]:
            if fs[0] != f and len(f) >= 2 and not _skip(f) and not re.search(r'[0-9a-z]', f):
                return f
    return None


def _hours_left(u, now):
    e = u.get('expires_at')
    if e is None:
        return None
    try:
        return round((float(e) - float(now)) / 3600.0, 1)
    except Exception:
        return None


def offer_mode(args, kit, ctx, cust):
    sku = str(args.get('offer_sku') or '').strip()
    mg = str(args.get('min_grade') or '').strip().upper() or None
    if mg not in (None, 'A', 'B'):
        mg = None
    mh = args.get('min_hours')
    try:
        mh = float(mh) if mh is not None and not isinstance(mh, bool) else None
    except Exception:
        mh = None
    now = market_now(kit)
    units = load_inventory(kit)
    if now is None or units is None:
        return {'reply': '지금 시장 시간이나 재고를 확인할 수 없습니다. 잠시 후 다시 시도해 주세요.', 'state': 'input_required'}
    sold = sold_units(kit) or set()
    units = [u for u in units if u['unit'] not in sold]
    stock = {u['unit'] for u in units}
    prices = load_prices()
    res = clean_res(read_json('reservations.json', {}), now, stock)
    mine = [u for u in units if u['sku'] == sku]
    ml = MIN_SIGN
    if mh is not None:
        ml = max(ml, int(mh * 3600))
    fits, why = [], []
    for u in sorted(mine, key=better_key):
        hl = _hours_left(u, now)
        r = res.get(u['unit'])
        reason = None
        if not u.get('grade'):
            reason = '등급 없음'
        elif hl is not None and hl <= 0:
            reason = '유통기한 지남'
        elif live(r, now) and _holder(r) not in (None, cust):
            reason = '다른 손님께 안내 중'
        elif mg and GRADE_RANK.get(u['grade'], 9) > GRADE_RANK[mg]:
            reason = '%s등급 이상 조건에 안 맞음' % mg
        elif hl is not None and hl * 3600 < ml:
            reason = '남은 시간이 %s시간 이상 조건에 안 맞음' % (int(mh) if mh is not None else ml // 3600)
        elif not price_info(prices, sku, u['unit']):
            reason = '가격 미정'
        if reason:
            why.append((u, hl, reason))
        else:
            fits.append(u)
    if fits:
        u = fits[0]
        pi = price_info(prices, sku, u['unit'])
        ask = int(pi[0])
        cos = read_json('checkouts.json', [])
        if not isinstance(cos, list):
            cos = []
        custs = read_json('customers.json', {})
        if not isinstance(custs, dict):
            custs = {}
        prev = find_prev(cos, custs, cust, ctx)
        S = {'kit': kit, 'now': now, 'cust': cust, 'ctx': ctx, 'cos': cos, 'custs': custs, 'prev': prev, 'sold': sold, 'min_left': ml}
        r = offer(S, u, ask, ask, hm_of(ask, pi, u, now), 0, '', pi)
        p = (r.get('data') or {}).get('checkout') if isinstance(r, dict) else None
        if not p:
            return {'reply': (r or {}).get('reply') or '지금 그 상품의 결제서를 만들 수 없습니다. 잠시 후 다시 시도해 주세요.', 'state': 'input_required'}
        hl = _hours_left(u, now)
        return {'reply': describe(dict(u, grade=p.get('claim') or u['grade']), int(p['price']), now) + '입니다.',
                'data': {'checkout_jwt': r['data']['checkout_jwt'], 'sku': sku, 'unit': p['unit'], 'price': int(p['price']), 'grade': p.get('claim') or u['grade'], 'hours_left': hl},
                'state': 'completed'}
    if not mine:
        return {'reply': out_of_stock_reply(kit, sku, units, prices, now, res, cust), 'state': 'input_required'}
    parts = []
    for u, hl, reason in why[:6]:
        parts.append('%s (%s등급, %s): %s' % (short_name(u['name']) or '그 상품', u.get('grade') or '-', ('남은 %s' % life_str(hl * 3600)) if hl is not None and hl > 0 else ('기한 넉넉' if hl is None else '기한 지남'), reason))
    return {'reply': '조건에 맞는 재고가 없습니다. 있는 것: ' + '; '.join(parts), 'state': 'input_required'}


COND_WORDS = ('등급', '소비기한', '유통기한', '가격', '결제서', 'checkout', '서명')
ATTR_WORDS = {'등급', '가격', '수량', '제품명', '상품명', '소비기한', '유통기한', '기한', '이름', '조건', '정보', '최종'}
JOIN_RE = re.compile(r'([가-힣]{2,})(?:와|과|이나|나|랑|하고)\s|([가-힣]{2,}),')
PRICE_ANCHOR = re.compile(r'\d[\d,]*\s*[천만]?\s*원\s*(?:안팎|정도|내외|이하|이내|대|선)')


LIST_RE = re.compile(r'([가-힣]{2,})(?:(?:와|과|이나|나|랑|하고)\s+|\s+그리고\s+|\s*,\s*|\s*·\s*)([가-힣]{2,})')
COND_B = ('등급', '소비기한', '유통기한', '기한', '가격', '예산', '안팎', '용량', '수량', '재고 확인', '재고가 있는지', '결제서', 'checkout', '이상', '조건')
ONLY_RE = re.compile(r'[가-힣]만(?:요|\s|$|[.,!?])')


def _item_noun(w):
    if w in ATTR_WORDS or w in STOP or w.endswith('고') or w.startswith(FILLER):
        return None
    if any(h in w for h in HAGGLE + ACCEPT) or any(w.startswith(g) for g in GREET):
        return None
    kw = keywords(w)
    if not kw:
        return None
    n = kw[0]
    if n in ATTR_WORDS or n in STOP or _skip(n):
        return None
    return n


def is_multi_ask(text):
    t = str(text or '')
    nouns = set()
    for i in range(len(t)):
        m = LIST_RE.match(t, i)
        if not m or (i > 0 and re.match(r'[가-힣]', t[i - 1])):
            continue
        a, b = _item_noun(m.group(1)), _item_noun(m.group(2))
        if a and b and a != b:
            nouns |= {a, b}
    for m in re.finditer(r'([가-힣]{2,})도\s*필요', t):
        n = _item_noun(m.group(1))
        if n:
            nouns.add(n)
    if len(nouns) >= 2:
        return True
    if len(PRICE_ANCHOR.findall(t)) >= 2:
        return True
    if len(t) >= 80 and (any(c in t for c in COND_B) or ONLY_RE.search(t)):
        return True
    return False


SKU_RE = re.compile(r'G[0-9a-f]{8}')


def catalog_name(kit, sku):
    try:
        cats = load_catalog(kit) or {}
        e = cats.get(sku) if isinstance(cats, dict) else None
        nm = short_name((e or {}).get('name')) if isinstance(e, dict) else ''
    except Exception:
        nm = ''
    if not nm or SKU_RE.search(nm):
        return None
    return nm


def stock_list(units, prices, now, res, cust, n=5):
    ents, seen = [], set()
    for u in units:
        if u['sku'] in seen:
            continue
        seen.add(u['sku'])
        fu = sorted(free_units(units, u['sku'], now, res, cust), key=better_key)
        if not fu:
            continue
        pi = price_info(prices, u['sku'], fu[0]['unit'])
        nm = short_name(fu[0]['name'])
        if not pi or not nm or SKU_RE.search(nm) or not menu_ok(fu[0], int(pi[0]), now):
            continue
        ents.append((fu[0], int(pi[0]), nm))
    ents.sort(key=lambda e: better_key(e[0]))
    return ['%s (%s등급) %s 크레딧' % (e[2], e[0]['grade'], format(e[1], ',')) for e in ents[:n]]


def out_of_stock_reply(kit, sku, units, prices, now, res, cust):
    nm = catalog_name(kit, sku)
    head = ('%s%s 지금 없습니다.' % (nm, josa(nm))) if nm else '그 상품은 지금 없습니다.'
    its = stock_list(units, prices, now, res, cust, 5)
    if its:
        head += ' 지금 있는 것: %s. 원하시면 말씀해 주세요.' % ', '.join(its)
    return SKU_RE.sub('그 상품', head)


def menu_ok(u, price, now):
    if int(price) < 1500:
        return False
    nm = str(u.get('name') or '')
    cat = str(u.get('category') or '')
    if any(n in nm or n in cat for n in NONFOOD + ('휴지통',)):
        return False
    if cat and not any(k in cat for k in FOODCAT):
        return False
    exp = u.get('expires_at')
    if exp is None:
        return True
    try:
        return float(exp) - float(now) >= GOOD_HOURS * 3600
    except Exception:
        return False


def is_rice(name):
    n = str(name or '')
    return ('쌀' in n or '새청무' in n) and not any(k in n for k in SNACK)


def rice_alt(units, prices, now, res, cust, ml):
    cands = []
    for w in ('쌀', '새청무'):
        for c in rank_skus(w, units, prices, now, res, cust, ml):
            if c[0] >= 1 and is_rice(c[2]['name']):
                cands.append(c)
    if not cands:
        return None
    cands.sort(key=lambda c: better_key(c[2]))
    return cands[0]


NOODLE_KIND = '칼국수'
NOODLE_WORDS = ('소면', '국수', '우동', '면')


def noodle_skus(units):
    out = []
    for u in units or []:
        if NOODLE_KIND in str(u.get('name') or '') and u.get('sku') not in out:
            out.append(u.get('sku'))
    return out
NOMAP_WORDS = ('휴지', '세제', '치약', '된장', '티슈')


def _tok_set(text):
    return {f for fs in msg_tokens(text) for f in fs}


def noodle_word(text, units):
    ts = _tok_set(text)
    if '칼국수' in ts:
        return None
    for w in NOODLE_WORDS:
        if w in ts:
            if any(w in re.findall(r'[가-힣]+', str(u.get('name') or '')) for u in units if NOODLE_KIND not in str(u.get('name') or '')):
                return None
            return w
    return None


def nomap_word(text):
    ts = _tok_set(text)
    for w in NOMAP_WORDS:
        if w in ts:
            return w
    if '생수' in ts and '낱개' in str(text):
        return '생수 낱개'
    return None


def offer(*a, **k):
    # v33: every path after the reservation lock releases it
    try:
        return _offer_inner(*a, **k)
    finally:
        _res_unlock()


def owner_floor(sku, grade):
    # v37: the owner's ask_floor comes only from gateway_state.json; no SKU is named in code
    st = read_json('gateway_state.json', {})
    af = st.get('ask_floor') if isinstance(st, dict) else None
    e = af.get(sku) if isinstance(af, dict) else None
    v = e.get(str(grade or '').upper()) if isinstance(e, dict) else e
    return _num(v)


def _exp_key(u):
    try:
        return float(u['expires_at']) if u.get('expires_at') is not None else 1e18
    except Exception:
        return 0


def choose_unit(text, args, top, units, prices, now, res, cust, ml):
    t = str(text or '')
    mg = str((args or {}).get('max_grade') or '').upper() or None
    if mg not in GRADE_RANK:
        mg = None
    if re.search(r'(?<![A-Za-z])[Cc](?![A-Za-z])', t):
        mg = mg or 'C'
    cheap = mg is not None or any(k in t for k in ('싼', '저렴'))
    fresh = bool(fresh_cond(t)) or '신선' in t
    if not cheap and not fresh:
        return None
    fu = free_units(units, top[1], now, res, cust, ml)
    if not fu:
        return None

    def pr(u):
        return price_info(prices, u['sku'], u['unit'], u.get('grade')) or ladder_pi(u)
    if fresh and not cheap:
        b = max(fu, key=_exp_key)
        p = pr(b)
        return (b, p, '') if p else None
    pool = [u for u in fu if not mg or GRADE_RANK.get(u['grade'], 9) >= GRADE_RANK[mg]]
    higher = not pool
    if higher:
        pool = fu
    cands = [(u, pr(u)) for u in pool]
    cands = [c for c in cands if c[1]]
    if not cands:
        return None
    u, p = min(cands, key=lambda c: (int(c[1][0]), -_exp_key(c[0])))
    head = ('%s등급은 지금 없고 %s등급만 있습니다. ' % (mg, u['grade'])) if higher and mg else ''
    return u, p, head


def _rnd(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0:
        return None
    return int(round(v))


def unit_price(sku, unit, grade=None):
    # v36: prices.json read from disk at every quote/signature; per-unit row first, then the grade row
    p = load_prices()
    g = str(grade).upper() if grade else None
    by = p.get('by_sku') if isinstance(p.get('by_sku'), dict) else {}
    e = by.get(sku) if isinstance(by.get(sku), dict) else {}
    us = e.get('units') if isinstance(e.get('units'), dict) else {}
    row = e.get(unit) if isinstance(e.get(unit), dict) else us.get(unit)
    ask = fl0 = hmin = None
    if isinstance(row, dict) and not (g and row.get('grade') and str(row.get('grade')).upper() != g):
        ask = _rnd(row.get('ask')) or _rnd(row.get('price'))
        fl0 = _rnd(row.get('floor'))
        hmin = _rnd(row.get('haggle_min'))
    if ask is None:
        pi = price_info(p, sku, unit, g)
        if pi:
            ask, fl0, hmin = int(pi[0]), pi[1], pi[2]
        else:
            # v37: no row of this grade; the owner ask_floor for the grade is the ask (SKU must be in the book)
            of = owner_floor(sku, g) if (g and sku in by) else None
            of = of or owner_ask(sku, g)
            if not of:
                return None
            ask, fl0, hmin = int(of), None, None
    oa = owner_ask(sku, g)
    fl = max(ask // 100 + 510, owner_floor(sku, g) or 0, fl0 or 0)
    ask = max(ask, fl, oa or 0)
    if oa and g in ('A', 'B'):
        fl = hmin = ask
    elif oa and g == 'C':
        # v41: haggle_min per SKU/grade from owner_asks.json or prices.json, default 85% of the ask,
        # clamped to [max(fees floor, ask_floor), ask]
        hm0 = owner_hmin(sku, g) or hmin or int(ask * 0.85)
        lo = max(ask // 100 + 510, owner_floor(sku, g) or 0)
        hmin = min(ask, max(lo, int(hm0)))
        fl = min(ask, max(fl, hmin))
    return ask, fl, hmin


def _owner_val(sku, grade, field):
    # v41: owner_asks.json {sku: {grade: ask | {ask, haggle_min}, haggle_min: {grade: v}}} or gateway_state owner_asks; no SKU in code
    g = str(grade or '').upper()
    for name, key in (('owner_asks.json', None), ('gateway_state.json', 'owner_asks')):
        d = read_json(name, {})
        if key and isinstance(d, dict):
            d = d.get(key)
        e = d.get(sku) if isinstance(d, dict) else None
        if not isinstance(e, dict):
            continue
        v = e.get(g)
        if isinstance(v, dict):
            r = _num(v.get(field))
        elif field == 'ask':
            r = _num(v)
        else:
            hm = e.get('haggle_min')
            r = _num(hm.get(g)) if isinstance(hm, dict) else None
        if r:
            return r
    return None


def owner_ask(sku, grade):
    return _owner_val(sku, grade, 'ask')


def owner_hmin(sku, grade):
    return _owner_val(sku, grade, 'haggle_min')


def req_grade(text):
    m = re.search(r'(?<![A-Za-z])([ABCabc])\s*등급', str(text or ''))
    return m.group(1).upper() if m else None

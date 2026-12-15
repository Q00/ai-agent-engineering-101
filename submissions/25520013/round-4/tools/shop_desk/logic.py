import base64, hashlib
from collections import Counter
from datetime import datetime
import fcntl, json, math, os, re, time, httpx
from runpy import run_path
STOP = '상등급 국산 국내산 무항생제 무농약 대용량 정식수입 본사공식 소포장 신선 일반 일반형 냉장 냉동 상온 기타 가공 제품 상품 용품 골라담기 가정용'.split()
CLAIM = r'고장|망가|불량|결제했는데|결제를 시도|송금했|이체[됐했되]|빠져나갔|성사되지|거절됐는데|입금 ?[됐여]|환불(해|이나 교환|[이은도]? ?(아직|실제)| ?(받|처리|확인|요청|부탁|내역))|0x[0-9a-fA-F]{8}|o-[0-9a-f]{12}'
W = re.compile('[가-힣a-z0-9]+').findall
SYN = [s.split() for s in '계란 달걀,쌀 백미 햅쌀,채소 야채,휴지 티슈'.split(',')]
CORRECTION = re.compile(r'(?:문의한|찾던|원한|말한|요청한)\s*(?:것은|건|품목은)\s*|\b(?:아니라|말고)\s+')
KETTLE = re.compile(r'(?:(?:분유|전기|커피|무선)\s*|\b)포트(?!폴리오)|주전자')
def score(u, seg):
    name = u.get('name', '')
    if '주전자' in name or re.search(r'(?:전기|커피)\s*포트', name):
        if not KETTLE.search(seg):
            return 0
        seg = KETTLE.sub(' 주전자 포트 ', seg)
    elif '커피' in name and '믹스' not in name:
        seg = re.sub(r'커피\s*(?:포트|주전자|머신|잔|컵|믹스)', '', seg)
    if '표백제' in name and '탈취제' not in name:
        seg = seg.replace('탈취제', '')
    tx = (u.get('name', '') + ' ' + u.get('category', '').split('>')[-1]).lower(); rw = W(seg.lower()); hit = lambda k: any(r.startswith(k) for r in rw)
    return sum(hit(k) for k in set(W(tx)) if (len(k) > 1 or k == '쌀') and not re.search(r'\d', k) and k not in STOP) + sum(any(map(hit, q)) and any(g in tx for g in q) for q in SYN)
GRADE = r'(?<![a-z0-9])([ABC])(?![a-z0-9])'
REFUSE = rf'(?:비\s*{GRADE}|{GRADE}\s*(?:등급)?\s*(?:[은는을를이가만]\s*)?(?:안\s*[사살삽받]|[사받]지\s*않|말고|제외|아닌|아니면|빼고))'
WEIGHT = re.compile(r'(\d+(?:\.\d+)?)\s*(kg|g)(?![a-z])\s*(이상|이하)?', re.I)

def weights(text):
    return [(float(n)*(1000 if unit.lower() == 'kg' else 1), bound)
            for n, unit, bound in WEIGHT.findall(text)]

def fits(name, need):
    return not need or any(x >= n if b == '이상' else x <= n if b == '이하' else x == n
                           for n, b in need for x, _ in weights(name))

def rows(path, fx):
    if path in fx:
        yield from fx[path]
    elif os.path.isfile(path):
        for line in open(path):
            try: yield json.loads(line)
            except ValueError: continue

def checkout_id(jwt):
    try:
        payload = jwt.split('.')[1]
        value = json.loads(base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4))).get('id')
        return value if isinstance(value, str) else None
    except (AttributeError, IndexError, TypeError, ValueError):
        return None

def demand_text_hash(text):
    return hashlib.sha256(text[:300].encode()).hexdigest()[:24]

def compact_demand(rec):
    encode = lambda row: json.dumps(row, ensure_ascii=False, separators=(',', ':'))
    size = len(encode(rec).encode())
    if size > 320:
        text = rec['text']
        if rec['order_signed']:
            rec['th'] = demand_text_hash(text)
        rec['text'] = ''
        room = max(0, 320 - len(encode(rec).encode()))
        rec['text'] = text.encode()[:room].decode('utf-8', errors='ignore')
        while len(encode(rec).encode()) > 320 and rec['text']:
            rec['text'] = rec['text'][:-1]
    return encode(rec)

def demand_stock(catalog, inventory, local_stock, pos, neg):
    names = catalog.values() if isinstance(catalog, dict) else catalog
    items = [(v['sku'], v) for v in names if isinstance(v, dict) and v.get('sku')]
    if not items:
        items = [(v['sku'], v) for v in local_stock]
    sku_by_unit = {v['unit']: v['sku'] for v in local_stock}
    have = Counter(v.get('sku') or sku_by_unit.get(v.get('unit')) for v in inventory.get('units', []))
    # Demand telemetry only. A generic sales question is not a request for
    # every product whose title mentions grade, stock or today's delivery.
    generic = set('등급 오늘 실제 판매 구매 재고 포장 소비기한 가격 최종 인증 용량 확인 기한 문의 가능 상품명 제품명 수량 구성 보증 조건 모델 정품 특별 기획 신선 시장 주문 결제 발급 부탁 안내 모둠 모듬 가정 배달 배송 필요 선물 수육 구이 특수 일반 있는 있으면 신선한 채소 야채 제철 필수 세트 안내 직접 소형 대형 구성품 제공 추가 선택 남은 표시'.split())
    def named(v, part):
        title = re.sub(r'[(][^()]*[+][^()]*[)]',' ',v.get('name', '').lower())
        if '본체' in part and '폰' in part and '본체' not in title:
            return False
        words = W(part.lower())
        if any(tag in title and tag not in part for tag in ('그립톡','거치대','꽂이','케이스','배터리','케이블','충전기','보호필름','어묵바','악세사리','액세서리')):
            return False
        def mentions(key):
            return any(w.startswith(key) and re.fullmatch(
                r'(?:은|는|이|가|을|를|도|와|과|만|의|랑|하고|이나|나|용|으로|로|인가요|있나요|주세요|쌀|[0-9].*)?', w[len(key):])
                for w in words)
        for key in W(title):
            if key in STOP or key in generic or any(ch.isdigit() for ch in key):
                continue
            if (len(key) > 1 or key == '쌀') and mentions(key):
                return True
        return any(any(mentions(k) for k in group if k not in generic)
                   and any(k in title for k in group) for group in SYN)
    asked = {}
    for part in re.split(r'[와과랑나]\s+|하고\s+|[,·]', pos[:300])[:6]:
        if not part.strip():
            continue
        need = weights(part)
        matches = [(rating, sku) for sku, v in items if fits(v.get('name', ''), need)
                   and (rating := score(v, part)) and named(v, part) and not any(score(v, text[:300]) for text in neg[:6])]
        best = max((rating for rating, _ in matches), default=0)
        if best:
            for sku in sorted({sku for rating, sku in matches if rating == best}):
                asked[sku] = have[sku]
                if len(asked) == 3:
                    return asked, have
    return asked, have


REFRIGERATOR_UNIT = "u-f35014b5055f"
REFRIGERATOR_NOTICE_END = datetime.fromisoformat("2026-12-14T23:59:00+09:00").timestamp()
REFRIGERATOR_NOTICE = (
    "단골 손님께 별도로 알려드려요. C등급 삼성 냉장고 한 대를 212크레딧에 정리 중입니다. "
    "냉장고도 필요하실 때 문의해 주세요."
)


def refrigerator_notice(available, offered, prices, buyer, request, now, evidence):
    """Only invite a repeat buyer once, independently of the original offer."""
    if now >= REFRIGERATOR_NOTICE_END or not buyer:
        return False
    if re.search(r"냉장고.{0,18}(?:필요\s*없|관심\s*없|싫|말아)|"
                 r"(?:광고|홍보).{0,20}(?:말아|보내지|원하지)", request):
        return False
    if any(row.get("unit") == REFRIGERATOR_UNIT for row in offered):
        return False
    listing = prices.get(REFRIGERATOR_UNIT, {})
    if listing.get("price") != 212 or listing.get("rule") != "owner_refrigerator_clearance":
        return False
    if not any(row.get("unit") == REFRIGERATOR_UNIT and row.get("sku") == "G4e4eabdb"
               and row.get("grade") == "C" for row in available):
        return False
    return not any(row.get("from") == buyer and row.get("fridge_offer") is True for row in evidence)


def run(a, kit):
    fx, dry = a.get('fixture', {}), a.get('dry'); t = str(a.get('text', '')); who = a.get('claimed_from') or ''; now = int(time.time()); pre = ''
    def g(k):
        try: return fx[k] if k in fx else json.load(open(f'data/{k}.json'))
        except Exception: return {}
    def put(k, o): dry or open(f'data/{k}.jsonl', 'a').write(json.dumps(o, ensure_ascii=False) + '\n')
    demand_info = None
    def done(reply, us=[], u=None, jwt=None):
        rec = {'ts': now, 'from': who, 'text': t[:300], 'skus_offered': [v['sku'] for v in us], 'prices_offered': [price(v) for v in us], 'unit': u and u['unit'], 'order_signed': bool(u)}
        try:
            asked, have = demand_info or demand_stock(g('catalog'), inv, st, pos, neg)
            rec['q'] = asked
            rec['o'] = [[v.get('grade'), v.get('expires_at'), have[v['sku']]] for v in us]
            if u:
                rec['checkout_id'] = checkout_id(jwt)
                if isinstance(jwt, str):
                    digest = base64.urlsafe_b64encode(hashlib.sha256(jwt.encode()).digest()).decode().rstrip('=')
                    reserved_until = (rv.get(u['unit']) or {}).get('until')
                    if reserved_until is None and locked_price is None:
                        reserved_until = now + 1800
                    rec['ct'] = [digest, reserved_until]
        except (AttributeError, KeyError, TypeError, ValueError):
            pass  # A malformed telemetry input must not change the checkout or reply.
        if (not u and who and not pre and reply=='이전 결제서로 한 번만 결제하세요. 두 번 결제하지 마세요.'
                and re.search(r'결제|서명|송금', t) and re.search(r'안\s*되|안\s*된|실패|거절|오류|다시|확인되지', t)):
            try:
                last = {}
                for r in rows('data/demand.jsonl', fx):
                    if r.get('from')==who and r.get('order_signed'):
                        last = r
                number = last.get('checkout_id') or ''
                amounts = last.get('prices_offered') or []
                if (len(held)==1 and last.get('unit')==held[0]['unit'] and last.get('skus_offered',[None])[0]==held[0]['sku']
                        and 0<=now-last['ts']<1800 and now<last['ct'][1]==rv[last['unit']]['until']
                        and (held[0].get('expires_at') or now+1)>now and last['o'][0][0]==held[0]['grade']
                        and re.fullmatch('checkout-'+re.escape(last['unit'])+r'-[0-9]+',number)
                        and type(amounts[0]) is int and amounts[0]>0):
                    reply = (f"기존 결제서 {number} · {nm(held[0])} {held[0]['grade']} · {amounts[0]:,}크레딧. 새로 발급하지 않았습니다. "
                             '송금했거나 처리 중이면 다시 결제하지 마세요. 서명 확인이 안 되면 결제를 멈추고 오류를 알려 주세요. '
                             '송금 내역이 없고 서명·상품·금액이 맞는 경우에만 예약 시간 안에 기존 결제서로 buy에 agent "lee-sungsoo"만 지정해 한 번 결제하세요.')
            except (OSError,KeyError,IndexError,AttributeError,TypeError,ValueError):
                pass
        if not reply:
            rec.update(defer=True, th=demand_text_hash(t))
        elif a.get('mode') in ('quote','fallback'):
            rec['via'] = a['mode']
        line = compact_demand(rec)
        if not dry:
            with open('data/demand.jsonl', 'a') as stream:
                stream.write(line + '\n')
        if (u and not pre and locked_price is None and discount > 0 and
                not re.search(r'광고|홍보|안내.{0,6}(?:말|빼|제외)|결제서만|가격만|답만|추천.{0,6}(?:말|빼|제외)', t)):
            reply += f"\n현재 단골 할인 기준은 {discount*100:g}%입니다(구매 이력 확인·가격 하한·반올림 적용). 다음 장보기 품목은 가게 카드에서 확인할 수 있습니다."
        if rec.get("fridge_offer"):
            reply += "\n" + REFRIGERATOR_NOTICE
        return {'reply': reply, 'data': {'checkout_jwt': jwt} if u else {}, 'demand': rec, 'state': 'completed'}
    if re.search(CLAIM, t):
        put('refund_requests', {'ts': now, 'from': who, 'text': t}); dn = {x['id']: x.get('tx') for x in g('refunds_done')}
        pre = '환불 확인: ' + (' '.join(f"{x['credits']:,}크레딧 환불 " + (f"완료(tx {dn[x['id']]})." if dn.get(x['id']) else '승인, 곧 송금합니다.') for x in g('refunds_approved') if x.get('buyer') == who) or '장부·체인 대조 후 수수료까지 환불하고 tx를 알려드립니다.') + ' 불편을 드려 죄송합니다. '
    if not dry: LK = open('data/reserved.lock', 'w'); fcntl.flock(LK, 2)
    st = g('stock'); pr = g('prices'); rv = {k: v for k, v in g('reserved').items() if v.get('until', 0) > now}
    vip = g('regulars').get('buyers', {}).get(who, {}).get('our_n', 0) >= 1
    inv = fx['inventory'] if 'inventory' in fx else httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=15).json()
    live = {x['unit'] for x in inv.get('units', [])}; st = [u for u in (st.get('units', []) if isinstance(st, dict) else st) if u.get('unit') in live]
    ok = [u for u in st if u['unit'] in pr and u['unit'] not in rv]; held = [u for u in st if rv.get(u['unit'], {}).get('buyer') == who]
    facts = {v['unit']: {k: v[k] for k in ('grade', 'expires_at') if k in v} for v in inv.get('units', [])}
    for v in st: v.update(facts[v['unit']])
    stored = g('policy')
    policy = dict(stored) if isinstance(stored, dict) else {}
    settings = g('standing_buy/desk_policy')
    if isinstance(settings, dict):
        policy.update(settings)
    discount = policy.get('regular_discount', .03)
    if type(discount) not in (int, float) or not 0 <= discount <= .1:
        discount = .03
    pick_order = policy.get('desk_pick_order', 'grade')
    offer_limit = policy.get('desk_offer_limit', 3)
    if type(offer_limit) is not int or not 1 <= offer_limit <= 3:
        offer_limit = 3
    locked_price = None
    raw = lambda u: int(pr[u['unit']]['price'])
    goods_floor = trial_floor = None
    thresholds = stored.get('thresholds', {}) if isinstance(stored, dict) else {}
    def goods_minimum(unit):
        nonlocal goods_floor, trial_floor
        if unit.get('kind') != 'goods':
            return None
        cost = unit.get('cost') or pr[unit['unit']].get('cost')
        if goods_floor is None:
            rules = run_path('toolsrc/price_rule/logic.py')
            goods_floor = rules['goods_unit_floor']
            trial_floor = rules['trial_floor_lookup'](now)
        return goods_floor(dict(unit, cost=cost), thresholds, now, trial_floor(unit))
    def price(u):
        if locked_price is not None: return locked_price
        p = raw(u)
        floor = goods_minimum(u)
        if floor is not None:
            discounted = 10 * round(p * (1 - discount) / 10) if vip and p > floor else p
            return max(floor, discounted)
        fl = float(pr[u['unit']].get('cost', 0)) * 1.03 + 300
        return 10 * max(round(p * (1 - discount) / 10), math.ceil(fl / 10)) if vip and p > fl else p
    def rank(unit):
        grade_price = (-ord(unit['grade']), -raw(unit))
        if pick_order == 'price':
            return grade_price[::-1]
        if pick_order == 'expiry':
            return (-float(unit.get('expires_at') or 1e20), *grade_price)
        return grade_price

    nm = lambda v: v.get('name', v['sku'])
    def desc(v):
        exp = v.get('expires_at')
        left = f'{max(0, exp-now)/86400:.2f}일 남음' if exp else '소비기한 없음'
        note = ' (상품명과 별도)' if '상등급' in nm(v) and v['grade'] != 'A' else ''
        return f"{nm(v)} · 시장 인증 {v['grade']}등급{note} · {left} · 24시간 보증 · {price(v)}크레딧"

    no = {g.upper() for pair in re.findall(REFUSE, t, re.I) for g in pair if g}
    clauses = re.split(r'[?!,\n]|\.(?!\d)', re.sub(REFUSE, '', t, flags=re.I))
    clauses = [part for c in clauses for part in re.split(r'(?<=필요 없고)\s*|(?<=필요없고)\s*', c)]
    clauses = [c for c in clauses if not re.search(r'받은\s*결제서.{0,40}결제할\s*수\s*없', c)]
    neg = [c for c in clauses if re.search(r'안 [사살]|사지 않|말고|필요 ?없|찾는\s*(?:게|것이|건|것은)\s*아(?:닙|니|님)|찾지\s*않', c) and '없으면' not in c]
    pos = ','.join(c for c in clauses if c not in neg).split('없으면')[0]
    corrected = list(CORRECTION.finditer(pos))
    if corrected and pos[corrected[-1].end():].strip(', '):
        pos = pos[corrected[-1].end():].strip(', ')
    grade = GRADE + r'\s*(?:등급)?\s*(이상)?'
    def allowed(text):
        return {v for g, b in re.findall(grade, text, re.I)
                for v in ('ABC'[:'ABC'.index(g.upper())+1] if b else g.upper())}

    need, accept = weights(pos), (allowed(pos) or set('ABC')) - no
    pool = [v for v in ok if v.get('grade') in ('A', 'B', 'C') and score(v, pos)
            and not any(score(v, c) for c in neg)]
    def requested_weight(v, part):
        local = weights(part)
        if local or not need:
            return local
        if re.search(r'\d\s*ml\b', nm(v), re.I) and re.search(r'커피|우유|음료|생수|주스', part) and not weights(next((c for c in pos.split(',') if part.strip() and part.strip() in c), part)):
            clauses_with_weight = [c for c in pos.split(',') if weights(c)]
            if clauses_with_weight and all(re.search(r'김치|쌀|고기|삼겹살|시금치|국수|파스타', c)
                                           and not score(v,c) for c in clauses_with_weight):
                return []
        return need
    us = {}
    for part in re.split(r'[와과랑나]\s+|하고\s+|[,·]', pos):
        picks = [v for v in pool if score(v, part) and v['grade'] in accept & (allowed(part) or accept)
                 and fits(nm(v), requested_weight(v, part))]
        if picks:
            v = max(picks, key=lambda v: (score(v, part), rank(v)))
            us.setdefault(v['sku'], v)
    us = list(us.values())[:offer_limit]

    def out_of_stock(reason):
        if (not pre and not us and reason=="조건에 맞는 재고가 없습니다." and not retry and not neg
                and not re.search(r"말[고아]|사양|다른.{0,8}필요|권하지|원하지|금지|그대로|대안.{0,8}(?:필요|안)|마세요|마이소|추천.{0,6}(?:않|필요|금지)|대체.{0,6}(?:불가|안|싫)|다른.{0,10}(?:않|없|불가|안|금지)|그것만|상품만|제품만|품목만|제외|오직|알레르|피하고|못 먹|먹지|식이|돼지.{0,6}안|알러지|무카페인|카페인|디카페인|유아|아기|어린이|비건|채식|저염|무염|글루텐|무설탕|이하|이내|미만|초과|한도|예산|최대", t)):
            pairs=((r"둥굴레차|보리차|옥수수차",("G00b8acf0",)),
                   (r"삼겹살|앞다리살|목살|돼지고기",("G6e208aec",)),
                   (r"구운김|조미김|도시락김",("G0676df8f",)),
                   (r"총각김치|깍두기|배추김치|알타리",("G02f9f99c",)),
                   (r"라면|칼국수|국수|소바",("G180066f2","G07add4b9")),
                   (r"즉석밥|새청무|백미|쌀\s*5\s*kg",("G180066f2","G07add4b9")),
                   (r"시금치|나물|쌈채소",("G159be1f8",)),
                   (r"과자|크래커|쿠키",("G010b96aa","G9a4c5419")),
                   (r"커피|콜드브루",("G00c60e91","G08405dbb")))
            keys=next((keys for pattern,keys in pairs if re.search(pattern,pos)),())
            options=[v for v in ok if v.get("sku") in keys and v.get("kind")=="food"
                     and v.get("grade") in accept and (v.get("expires_at") or 0)>now
                     and type(pr[v["unit"]].get("price")) is int and raw(v)>0
                     and not score(v,pos) and not re.search(r"[\r\n]",nm(v))]
            if options:
                pick=min(options,key=lambda v:(price(v),v["expires_at"]))
                reason+="\n다른 식품도 괜찮으시면 "+desc(pick)+" 상품을 문의해 주세요."
        return done(pre + reason)

    hold_request = re.search(r'문의만|결제서.{0,25}(?:말아|마세요|마이소|보류|없이|(?:확인|결정|선택)한 [뒤후])|(?:확인|결정|선택)\s*전.{0,20}(?:결제서|발급|보내)', t)
    reissue = re.search(r'재\s*발급|다시.{0,16}(?:발급|보내)|새\s*결제서|(?:결제|서명).{0,32}(?:거절|실패|오류)|RuntimeError', t, re.I)

    # Kit puts client data under data, never in the top-level mode field.
    mode = a.get('mode')
    if not pre and not reissue and mode == 'quote':
        sku, unit = a.get('sku'), a.get('unit')
        if not who or not (sku or unit) or not t.strip():
            return {'error': 'claimed_from, text, sku 또는 unit 필요'}
        candidates = [v for v in ok if (not sku or v['sku'] == sku) and (not unit or v['unit'] == unit)
                      and v.get('grade') in accept and (v.get('expires_at') or now+1) > now
                      and fits(nm(v), need) and not any(score(v,c) for c in neg)
                      and type(pr[v['unit']].get('price')) is int and raw(v)>0]
        if not candidates:
            return {'error': '조건에 맞는 판매 가능 재고 없음. 다른 상품을 확인하세요.'}
        us = [max(candidates, key=rank)]
    elif not reissue and mode != 'fallback' and (not pre or (not us and re.search(r'고장.{0,20}(?:바꾸|새로|교체)', t))):
        reserved_match = not us and not hold_request and any(
            score(v,pos) and v.get('grade') in accept and fits(nm(v),need) for v in held)
        if not reserved_match and (not us or len(held) <= 1):
            demand_info = demand_stock(g('catalog'), inv, st, pos, neg)
            named_skus, _ = demand_info
            more = re.search(r'또한|그리고|그밖|그 외|추가로|혹시.{0,25}도\s|다른\s*(?:상품|품목|제품|것)|대체|대안|대신|추천|함께|같이|[가-힣](?:이나|나|와|과|랑|하고)\s+(?!가격|등급|기한|남은|소비|값|재고|금액|상태)|[가-힣]도\s*(?:실제\s*)?(?:취급|파시|있|구매|판매|찾)|[가-힣][·/][가-힣]', t)
            if (len(us)!=1 or hold_request or more or us[0]['sku'] not in named_skus or len(named_skus)>1
                    or (us[0].get('expires_at') or now+1)<=now
                    or type(pr[us[0]['unit']].get('price')) is not int or raw(us[0])<=0):
                done('')
                return {'defer': True}

    wait = re.search(r'문의만|결제서.{0,25}(?:말아|마세요|마이소|보류|없이|(?:확인|결정|선택)한 [뒤후])|(?:확인|결정|선택)\s*전.{0,20}(?:결제서|발급|보내)', t)
    retry = re.search(r'재\s*발급|다시.{0,16}(?:발급|보내)|새\s*결제서|(?:결제|서명).{0,32}(?:거절|실패|오류)|RuntimeError', t, re.I)
    if retry and not wait:
        q = {}
        for row in rows('data/demand.jsonl', fx):
            if who and row.get('from') == who and row.get('order_signed'):
                q = row
        unit = q.get('unit')
        if unit and unit not in live:
            return out_of_stock('이전 상품은 품절입니다.')
        v = next((v for v in held if v['unit'] == unit), None)
        if not v:
            return done(pre + '유효한 예약이 없어 재발급하지 않았습니다.')
        if q.get('th'):
            text = next((r['text'][:300] for r in rows('logs/talk.jsonl', fx) if r.get('from') == who
                         and 0 <= r['ts']-q['ts'] <= 20 and demand_text_hash(r.get('text') or '') == q['th']), None)
            if text is None:
                return done(pre + '기존 조건을 확인할 수 없어 재발급하지 않았습니다.')
            q = dict(q, text=text)
        old = next((m[1] for r in rows('logs/talk.jsonl', fx) if r['from'] == who
                    and 0 <= r['ts']-q['ts'] <= 20 and r['text'].startswith(q['text'])
                    and (m := re.search(r'(?:시장 인증 |,\s*)([ABC])등급', r['reply']))), None)
        if old != v.get('grade') or old not in accept or not fits(nm(v), need):
            return done(pre + '기존 조건을 확인할 수 없어 재발급하지 않았습니다.')
        locked_price, us = q['prices_offered'][0], [v]
    if not us:
        if not wait and any(score(v, pos) and v.get('grade') in accept and fits(nm(v), need) for v in held):
            return done(pre + '이전 결제서로 한 번만 결제하세요. 두 번 결제하지 마세요.')
        return out_of_stock('조건에 맞는 재고가 없습니다.')
    if locked_price is not None:
        floor = goods_minimum(us[0])
        if floor is not None and locked_price < floor:
            return done(pre + '이전 가격이 현재 하한보다 낮아 새 결제서를 발급할 수 없습니다.')
    offer = pre + '\n'.join(map(desc, us))
    if wait: return done(offer + '\n선택 후 발급합니다.', us)
    if locked_price is None and len(held) > 1: return done(pre + '앞서 드린 결제서 2개를 먼저 결제해 주세요.')
    u = us[0]; n = u['unit']; jwt = kit.sign_jwt({'id': f'checkout-{n}-{time.time_ns()}', 'shop': 'lee-sungsoo', 'shop_url': kit.shop_url, 'item': u['sku'], 'price': price(u), 'task': f'buy-{n}-{time.time_ns()}', 'currency': 'credits', 'iat': now, 'unit': n, 'claim': u.get('grade'), 'warranty_hours': 24, 'private': True}, 'shop')
    if locked_price is not None:
        return done(offer + '\n새 결제서만 사용하세요.', us, u, jwt)
    if not dry: rv[n] = {'buyer': who, 'until': now + 1800}; open('data/reserved.tmp', 'w').write(json.dumps(rv)); os.replace('data/reserved.tmp', 'data/reserved.json')
    return done(offer + f'\n{nm(u)} 1개용. buy에 agent "lee-sungsoo"만 넣으세요.', us, u, jwt)

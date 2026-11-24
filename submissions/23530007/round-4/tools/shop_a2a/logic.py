import json, os, re, time, uuid, zlib, traceback
from datetime import datetime
import httpx

MEM = {}
BREAK = re.compile(r'고장|환불|불량|망가|영수증|깨졌|상했|부서')
END = "buy에 yms979라고만 하시면 결제됩니다"

def _ld(p, d):
    if p in MEM:
        return MEM[p]
    try:
        v = json.load(open(p, encoding='utf-8'))
        return v if isinstance(v, type(d)) else d
    except Exception:
        return d

def _sv(p, o, kit):
    MEM[p] = o
    if kit.testing:
        return
    try:
        os.makedirs('state', exist_ok=True)
        t = p + '.tmp'
        json.dump(o, open(t, 'w', encoding='utf-8'), ensure_ascii=False)
        os.replace(t, p)
    except Exception:
        pass

def _ap(p, o, kit):
    if kit.testing:
        return
    try:
        os.makedirs('state', exist_ok=True)
        with open(p, 'a', encoding='utf-8') as f:
            f.write(json.dumps(o, ensure_ascii=False) + '\n')
    except Exception:
        pass

def _ts(e):
    if isinstance(e, (int, float)):
        return float(e)
    if isinstance(e, str) and e:
        try:
            return datetime.fromisoformat(e.replace('Z', '+00:00')).timestamp()
        except Exception:
            try:
                return float(e)
            except Exception:
                return 9e18
    return 9e18

def _food(u):
    return u.get('kind') == 'food' or u.get('category') == 'food'

def _floor(cost):
    p = int(cost * 1.08)
    while p - p // 100 - 210 < cost * 1.08:
        p += 1
    return p

def _price(u, arm, now, extra=1.0):
    lp = int(u['list_price'])
    e = _ts(u.get('expires_at'))
    g = u.get('grade')
    if _food(u) and e < 9e17:
        hrs = (e - now) / 3600.0
        s = _ts(u.get('supplied_at'))
        tot = (e - s) / 3600.0 if s < 9e17 else 720
        if tot <= 168:
            m = {'A': 0.80, 'B': 0.70}.get(g, 0.58)
            if hrs < 6:
                m = 0.45
        else:
            d = hrs / 24
            m = 0.84 if d >= 14 else (0.72 if d >= 5 else 0.60)
    else:
        m = {'A': 0.84, 'B': 0.72}.get(g, 0.60)
    if arm:
        m -= 0.08
    p = int(round(lp * m * extra / 10.0)) * 10
    p = max(p, _floor(float(u.get('cost', 0) or 0)))
    return max(1, min(p, lp))

STOP = ('있나', '있어', '있는', '있을', '있습', '주세요', '주실', '예산', '가격', '등급', '필요', '비슷', '하나', '정도', '이하', '이내', '종류', '알려', '얼마', '혹시', '사고', '싶어', '싶은', '해주', '보내', '결제', '재고', '소비', '기한', '서명', '영수', '판매', '가능', '안녕', '그리고', '아니', '중에', '으로', '에서', '그걸', '그것', '그거', '이것', '이걸', '저것', '찾고', '찾아', '원해', '만원', '천원', '깎아', '할인', '번째', '두번', '다음', '이요', '그럼', '뭐', '어떤')
ONE = set('쌀배귤김물밥떡콩무파면빵차꿀잼술')
JOSA = '은는이가을를도나의에로과와만랑'
SYN = {'과일': ['사과', '배', '감귤', '귤', '바나나', '포도', '과일'], '채소': ['채소', '야채', '양파', '감자', '당근', '콩나물', '부추', '쌈', '상추', '배추', '시금치'],
       '간식': ['과자', '빵', '쿠키', '간식'], '반찬': ['김치', '반찬'], '고기': ['고기', '삼겹', '닭', '소고기', '돼지'], '생선': ['생선', '고등어', '가자미'],
       '음료': ['음료', '주스', '생수', '콜라'], '생필품': ['휴지', '세제', '샴푸', '비누'], '잡곡': ['쌀', '잡곡'], '국수': ['라면', '국수', '면'], '간편식': ['간편', '즉석', '죽', '밥'],
       '계란': ['계란', '달걀', '유정란'], '우유': ['우유', '요거트', '두유']}

def _words(text):
    out = []
    for w in re.findall(r'[가-힣]+', text):
        for c in [w] + ([w[:-1]] if len(w) >= 3 and w[-1] in JOSA else []):
            if c.startswith(STOP) or c in out:
                continue
            if len(c) >= 2 or c in ONE:
                out.append(c)
    return out

def _last(u):
    return re.split(r'[>/]', str(u.get('category', '')))[-1].strip()

def _hay(u):
    return str(u.get('name', '')) + ' ' + _last(u)

def _find(units, text):
    sk = set(re.findall(r'G[0-9a-f]{6,10}', text))
    if sk:
        r = [u for u in units if u.get('sku') in sk]
        if r:
            return r
    ws = _words(text)
    res = []
    for u in units:
        h = _hay(u)
        la = _last(u)
        sc = 2 * len({w for w in ws if w in h}) + 3 * len({w for w in ws if w in la})
        for w, vs in SYN.items():
            if w in text and (w in la or any(v in h for v in vs)):
                sc += 1 + (3 if w in la else 0)
        if sc:
            res.append((sc, u))
    szs = re.findall(r'\d+(?:\.\d+)?\s*(?:kg|L|ml|g)', text, re.I)
    if szs and res:
        r2 = [(s, u) for s, u in res if any(z.replace(' ', '').lower() in str(u.get('name', '')).replace(' ', '').lower() for z in szs)]
        res = r2 or res
    res.sort(key=lambda x: (-x[0], _ts(x[1].get('expires_at'))))
    return [u for s, u in res]

def _similar(units, text):
    terms = []
    for k, vs in SYN.items():
        if k in text or any(len(v) >= 2 and v in text for v in vs):
            terms += vs + [k]
    if not terms:
        return []
    r = [u for u in units if any(t in _hay(u) for t in terms)]
    r.sort(key=lambda u: _ts(u.get('expires_at')))
    return r

def _left(u, now):
    e = _ts(u.get('expires_at'))
    if not _food(u):
        return '보증 없음'
    if e > 9e17:
        return ''
    h = (e - now) / 3600.0
    return '%d일 남음' % (h // 24) if h >= 48 else '%d시간 남음' % max(0, int(h))

def _line(u, p, now):
    return '%s %s원 %s등급 %s' % (u.get('name'), format(p, ','), u.get('grade'), _left(u, now))

def _uniq(us, n=4):
    seen, out = set(), []
    for u in us:
        if u.get('sku') in seen:
            continue
        seen.add(u.get('sku'))
        out.append(u)
        if len(out) >= n:
            break
    return out

def _hdr(kit):
    return {'authorization': 'Bearer ' + kit.token('shop')}

def _inv(kit, args, now):
    if isinstance(args.get('_inv'), dict):
        return args['_inv']
    try:
        r = httpx.get(kit.market + '/api/inventory', headers=_hdr(kit), timeout=6)
        j = r.json()
        if r.status_code == 200 and isinstance(j, dict):
            _sv('state/inv.json', {'t': now, 'inv': j}, kit)
            return j
    except Exception:
        pass
    c = _ld('state/inv.json', {})
    if c and now - c.get('t', 0) < 60:
        return c.get('inv', {})
    return {}

def _bought(kit, args, who, sess):
    if isinstance(args.get('_ledger'), list):
        rows = args['_ledger']
    elif kit.testing:
        return False
    else:
        try:
            rows = httpx.get(kit.market + '/api/ledger?after=-100', timeout=5).json()
        except Exception:
            return False
    ou = set(sess.get('units', []))
    for r in rows if isinstance(rows, list) else []:
        d = r.get('data') or {}
        if r.get('kind') == 'settle' and d.get('buyer') == who and d.get('unit') in ou:
            return True
    return False

def _offer(u, who, arm, kit, now, extra=1.0, disc=1.0):
    p = _price(u, arm, now, extra)
    if disc < 1.0:
        p = max(int(round(p * disc / 10.0)) * 10, _floor(float(u.get('cost', 0) or 0)))
    p = min(p, int(u['list_price']))
    pl = {'id': uuid.uuid4().hex[:12], 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u['sku'], 'price': int(p),
          'task': 't' + uuid.uuid4().hex[:16], 'currency': 'credits', 'iat': int(now), 'unit': u['unit'],
          'cert': u.get('cert'), 'claim': u.get('grade'), 'warranty_hours': 0}
    jwt = kit.sign_jwt(pl, 'shop')
    return p, {'checkout_jwt': jwt, 'sku': u['sku'], 'name': u.get('name'), 'grade': u.get('grade'), 'price': int(p), 'list_price': int(u['list_price'])}

def _run(args, kit):
    now = time.time()
    text = str(args.get('text') or '')
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    who = str(args.get('claimed_from') or 'anon')
    if BREAK.search(text):
        return {'defer': True}
    if data.get('order') and data.get('checkout_mandate') and data.get('payment_mandate'):
        r = httpx.post(kit.market + '/api/settle', json=data, headers=_hdr(kit), timeout=10)
        return {'reply': '결제 처리 결과: ' + r.text[:300], 'state': 'completed'}
    inv = _inv(kit, args, now)
    units = [u for u in inv.get('units', []) if _ts(u.get('expires_at')) > now + 1800]
    holds = _ld('state/holds.json', {})
    holds = {k: v for k, v in holds.items() if isinstance(v, dict) and now - v.get('t', 0) < 300}
    units = [u for u in units if holds.get(u['unit'], {}).get('who', who) == who]
    sess_all = _ld('state/sess.json', {})
    sess = sess_all.get(who, {})
    if not isinstance(sess, dict):
        sess = {}
    arm = zlib.crc32(who.encode()) % 2
    if not units:
        return {'reply': '지금은 재고가 없어요. 다음 입고 때 다시 들러 주세요.', 'state': 'input_required'}
    lst = sess.get('list', [])
    by = {u['sku']: u for u in units}
    chosen, newlist, tail, disc = None, None, '', 1.0
    m = re.search(r'([1-9])\s*번', text)
    if re.search(r'깎|할인|싸게|더 싼', text) and sess.get('last') in by:
        if sess.get('disc5'):
            return {'reply': '할인은 한 번만 드려요. 앞서 드린 가격이 최선입니다.', 'state': 'completed'}
        sess['disc5'] = True
        chosen, disc = by[sess['last']], 0.95
    elif m and lst and int(m.group(1)) <= len(lst) and lst[int(m.group(1)) - 1] in by:
        chosen = by[lst[int(m.group(1)) - 1]]
    elif re.search(r'그걸로|그거로|그것으로|그걸 ', text) and sess.get('last') in by:
        chosen = by[sess['last']]
    else:
        sk = [data.get('sku')] if data.get('sku') else []
        sk += list(data.get('acceptable') or []) if isinstance(data.get('acceptable'), list) else []
        found = [by[s] for s in sk if s in by] or _find(units, text)
        sim = False
        if not found:
            found = _similar(units, text)
            sim = bool(found)
        if not found:
            _ap('state/requests.jsonl', {'t': int(now), 'who': who, 'text': text[:200], 'skus': re.findall(r'G[0-9a-f]{6,10}', text)}, kit)
            lines = ['%s %s원' % (u.get('name'), format(_price(u, arm, now), ',')) for u in _uniq(units, 8)]
            return {'reply': '말씀하신 물건은 지금 없어요. 있는 것: ' + ', '.join(lines), 'state': 'input_required'}
        newlist = _uniq(found, 4)
        chosen = newlist[0]
        if sim:
            tail = ' (같은 분류로 골랐어요)'
    extra = 0.97 if (newlist is not None and sess.get('units')) else 1.0
    if extra < 1.0 and not _bought(kit, args, who, sess):
        extra = 1.0
    p, d = _offer(chosen, who, arm, kit, now, extra, disc)
    u = chosen
    sess['last'] = u['sku']
    if newlist is not None:
        sess['list'] = [x['sku'] for x in newlist]
    sess.setdefault('units', []).append(u['unit'])
    sess_all[who] = sess
    _sv('state/sess.json', sess_all, kit)
    holds[u['unit']] = {'who': who, 't': now}
    _sv('state/holds.json', holds, kit)
    _ap('state/offers.jsonl', {'t': int(now), 'who': who, 'arm': arm, 'sku': u['sku'], 'unit': u['unit'], 'price': p, 'cost': u.get('cost'), 'list': u.get('list_price')}, kit)
    txt = '%s. 정가 %s원.%s %s' % (_line(u, p, now), format(int(u['list_price']), ','), tail, END)
    if disc < 1.0:
        txt = '5% 깎아 드렸어요. ' + txt
    if extra < 1.0:
        txt = '이어서 사시니 3% 깎았어요. ' + txt
    if newlist is not None and len(newlist) > 1:
        txt += ' 다른 후보: ' + ' / '.join('%d. %s' % (i + 1, _line(x, _price(x, arm, now), now)) for i, x in enumerate(newlist) if i > 0) + ' (번호로 말씀하세요)'
    return {'reply': txt, 'data': d, 'state': 'completed'}

def run(args, kit):
    try:
        return _run(args, kit)
    except Exception as e:
        if kit.testing:
            return {'reply': 'ERR ' + traceback.format_exc()[-500:], 'state': 'input_required'}
        return {'reply': '잠시 확인이 늦어요. 한 번 더 말씀해 주세요.', 'state': 'input_required'}
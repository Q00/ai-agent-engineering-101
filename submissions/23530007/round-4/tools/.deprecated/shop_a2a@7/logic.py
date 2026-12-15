import json, os, re, time, uuid, zlib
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
    if kit.testing:
        MEM[p] = o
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

STOP = ('있나', '있어', '있는', '있을', '있습', '주세요', '주실', '예산', '가격', '등급', '필요', '비슷', '하나', '정도', '이하', '이내', '종류', '알려', '얼마', '혹시', '사고', '싶어', '싶은', '해주', '보내', '결제', '재고', '소비', '기한', '서명', '영수', '판매', '가능', '안녕', '그리고', '아니', '중에', '으로', '에서', '그걸', '그것', '그거', '이것', '이걸', '저것', '찾고', '찾아', '원해', '만원', '천원', '깎아', '할인', '번째', '두번', '다음', '이요', '그럼')
JUNK = {'신선', '고체', '기타', '식품', 'food', '제품', 'fresh', 'Fresh'}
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

def _hay(u):
    return str(u.get('name', '')) + ' ' + str(u.get('category', ''))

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
        hit = {w for w in ws if w in h}
        sc = 2 * len(hit)
        for w, vs in SYN.items():
            if w in text and any(v in h for v in vs):
                sc += 1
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

def _inv(kit, args, now):
    if isinstance(args.get('_inv'), dict):
        return args['_inv']
    try:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=6)
        j = r.json()
        if isinstance(j, dict) and 'units' in j:
            _sv('state/inv.json', {'t': now, 'inv': j}, kit)
            return j
    except Exception:
        pass
    c = _ld('state/inv.json', {})
    if now - c.get('t', 0) < 60 and isinstance(c.get('inv'), dict):
        return c['inv']
    return {}

def _checkout(u, p, kit, now):
    pl = {'id': uuid.uuid4().hex[:12], 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u['sku'], 'price': int(p),
          'task': uuid.uuid4().hex, 'currency': 'credits', 'iat': int(now), 'unit': u['unit'], 'cert': u.get('cert'),
          'claim': u.get('grade'), 'warranty_hours': 0}
    return {'checkout_jwt': kit.sign_jwt(pl, 'shop'), 'sku': u['sku'], 'name': u.get('name'), 'grade': u.get('grade'),
            'price': int(p), 'list_price': int(u['list_price'])}

def _run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    who = str(args.get('claimed_from') or 'anon')
    now = time.time()
    if BREAK.search(text):
        return {'defer': True}
    if data.get('order') and data.get('checkout_mandate') and data.get('payment_mandate'):
        r = httpx.post(kit.market + '/api/settle', json=data, headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=10)
        return {'reply': '결제 처리 결과: ' + r.text[:300], 'state': 'completed'}
    inv = _inv(kit, args, now)
    holds = _ld('state/holds.json', {})
    holds = {k: v for k, v in holds.items() if isinstance(v, list) and len(v) == 2 and now - v[1] < 300}
    units = []
    for u in inv.get('units', []):
        try:
            int(u['list_price']); u['unit']; u['sku']
        except Exception:
            continue
        if _ts(u.get('expires_at')) <= now + 3600 and _food(u):
            continue
        h = holds.get(u['unit'])
        if h and h[0] != who:
            continue
        units.append(u)
    byunit = {u['unit']: u for u in units}
    sess = _ld('state/sessions.json', {})
    s = sess.get(who)
    if not isinstance(s, dict):
        s = {}
    if now - s.get('t', 0) > 1800:
        s = {}
    lst = []
    for x in s.get('list', []):
        if isinstance(x, str):
            lst.append(x)
        elif isinstance(x, dict) and x.get('unit'):
            lst.append(x['unit'])
    last = s.get('last')
    given = s.get('disc') if isinstance(s.get('disc'), dict) else {}
    offered = s.get('offered') if isinstance(s.get('offered'), list) else []
    arm = zlib.crc32(who.encode()) % 2
    t2 = re.sub(r'\s+', '', text)
    ords = {'첫번째': 0, '첫째': 0, '한번째': 0, '두번째': 1, '둘째': 1, '세번째': 2, '셋째': 2, '네번째': 3, '넷째': 3}
    idx = None
    m = re.search(r'(\d)번', t2)
    if m:
        idx = int(m.group(1)) - 1
    else:
        for k, v in ords.items():
            if k in t2:
                idx = v
    chosen, group, note = None, [], ''
    disc_ask = re.search(r'깎|할인|에누리|더싼|비싸', t2)
    if idx is not None and 0 <= idx < len(lst) and lst[idx] in byunit:
        chosen = byunit[lst[idx]]
    elif disc_ask and last in byunit:
        chosen = byunit[last]
        if given.get(last):
            p = _price(chosen, arm, now, 0.97 if offered and offered[0] != last else 1.0)
            cur = given[last]
            line = _line(chosen, cur, now)
            s.update({'t': now})
            sess[who] = s
            _sv('state/sessions.json', sess, kit)
            return {'reply': '이미 한 번 깎아 드렸습니다. 더는 어렵습니다.\n' + line + '\n' + END, 'data': _checkout(chosen, cur, kit, now), 'state': 'completed'}
        note = 'disc'
    else:
        ms = _find(units, text)
        if ms:
            group = _uniq(ms)
            chosen = group[0]
        elif re.search(r'그것도|다음|또', t2) and lst:
            j = lst.index(last) + 1 if last in lst else 0
            while j < len(lst) and lst[j] not in byunit:
                j += 1
            if j < len(lst):
                chosen = byunit[lst[j]]
        if chosen is None and last in byunit and re.search(r'그걸|그거|그것|이걸|이거|주세요|사겠|살게|결제', t2):
            chosen = byunit[last]
        if chosen is None:
            sim = _uniq(_similar(units, text))
            if sim:
                chosen = sim[0]
                note = 'sim'
                group = [chosen]
    if chosen is None:
        _ap('state/requests.jsonl', {'t': int(now), 'who': who, 'text': text[:200], 'skus': re.findall(r'G[0-9a-f]{6,10}', text)}, kit)
        alts = _uniq(sorted(units, key=lambda u: _ts(u.get('expires_at'))), 8)
        ls = ['%d. %s' % (i + 1, _line(u, _price(u, arm, now), now)) for i, u in enumerate(alts)]
        s.update({'t': now, 'list': [u['unit'] for u in alts]})
        sess[who] = s
        _sv('state/sessions.json', sess, kit)
        if not alts:
            return {'reply': '죄송합니다, 지금 드릴 재고가 없습니다.', 'state': 'input_required'}
        return {'reply': '말씀하신 건 없습니다. 있는 것:\n' + '\n'.join(ls) + '\n번호만 말씀해 주세요.', 'state': 'input_required'}
    extra = 0.97 if offered and chosen['unit'] not in offered else 1.0
    p = _price(chosen, arm, now, extra)
    if note == 'disc':
        p = max(int(round(_price(chosen, arm, now, extra) * 0.95 / 10.0)) * 10, _floor(float(chosen.get('cost', 0) or 0)))
        given[chosen['unit']] = p
    lines = []
    if len(group) > 1:
        lst2 = [u['unit'] for u in group]
        for i, u in enumerate(group):
            lines.append('%d. %s' % (i + 1, _line(u, p if u is chosen else _price(u, arm, now), now)))
        lines.append('다른 번호를 말씀하시면 바꿔 드립니다.')
    else:
        lst2 = lst if chosen['unit'] in lst else [chosen['unit']]
        if note == 'sim':
            lines.append('찾으시는 건 없지만 비슷한 이건 있습니다.')
        lines.append(_line(chosen, p, now))
    if extra < 1:
        lines.append('두 번째 물건이라 3% 깎았습니다.')
    if note == 'disc':
        lines.append('5% 깎아 드렸습니다.')
    lines.append(END)
    if chosen['unit'] not in offered:
        offered.append(chosen['unit'])
    s.update({'t': now, 'list': lst2, 'last': chosen['unit'], 'disc': given, 'offered': offered})
    sess[who] = s
    _sv('state/sessions.json', sess, kit)
    holds[chosen['unit']] = [who, now]
    _sv('state/holds.json', holds, kit)
    _ap('state/offers.jsonl', {'t': int(now), 'who': who, 'arm': arm, 'sku': chosen['sku'], 'unit': chosen['unit'], 'price': p, 'cost': chosen.get('cost'), 'list': chosen['list_price']}, kit)
    return {'reply': '\n'.join(lines), 'data': _checkout(chosen, p, kit, now), 'state': 'completed'}

def run(args, kit):
    try:
        return _run(args, kit)
    except Exception:
        return {'reply': '잠시 확인이 늦어졌습니다. 찾으시는 물건을 한 번 더 말씀해 주세요.', 'state': 'input_required'}
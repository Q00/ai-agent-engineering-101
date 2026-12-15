import re, time, json
MU_SPLIT = r'\s*(?:,|/|·|\+|그리고|및|이랑|하고|랑\s|와\s)\s*'
MU_TAIL = r'\s*(이 필요해요|가 필요해요|필요해요|필요합니다|있나요|있어요|있으세요|있습니까|주세요|사려고요|살게요|요)?[\s?.!~]*$'
MU_GREET = r'(?:^|(?<=\s))(안녕하세요|안녕하십니까|안녕|혹시|그리고|저기요|저기|실례지만|감사합니다|고맙습니다|사장님|좀|네)(?=$|[\s,.!?~])'
MU_STOP = ('상품명', 'SKU', 'sku', '등급', '기한', '가격', '이름', '날짜', '결제', '영수증', '주문서', '서명', '체크아웃', '부탁', '알려')
MU_END = '모두 사시려면 각 번호의 checkout_jwt로 buy를 한 번씩 하시면 됩니다(2번째부터 %d%% 할인 반영). 1번은 buy에 yms979만 넣어도 됩니다.'
MU_EN = {'soy milk': '두유', 'rice': '쌀', 'eggs': '계란', 'egg': '계란', 'milk': '우유', 'kimchi': '김치', 'tofu': '두부', 'potatoes': '감자', 'potato': '감자', 'onions': '양파', 'onion': '양파', 'water': '생수', 'ramen': '라면', 'noodles': '국수', 'apples': '사과', 'apple': '사과', 'fish': '생선', 'meat': '고기', 'bread': '빵', 'coffee': '커피', 'fruit': '과일', 'vegetables': '채소', 'snacks': '과자', 'tea': '차'}
MU_ALL = ('전부', '다 살게', '다 주세요', '다 사', '모두 살', '모두 주', '몽땅', '전체 다', '다 할게')
MU_EXC = r'([가-힣A-Za-z0-9]+?)(?:은|는|을|를|만)?\s*빼고'
MU_GRADEW = ('c', 'a', 'b', 'c등급', 'a등급', 'b등급', '씨', '등급')
MU_QTY = r'(\d+)\s*(?:개|팩|봉지|봉|병|판|통|묶음|포대)(?!\s*(?:짜리|들이|입))'
_MU_BLOB = [None]


def mu_norm(text):
    t = str(text or '')
    for k in sorted(MU_EN, key=len, reverse=True):
        t = re.sub(r'\b%s\b' % k, MU_EN[k], t, flags=re.I)
    t = re.sub(r'\band\b|&', ',', t, flags=re.I)
    return re.sub(r'\s*\n+\s*', ', ', t.strip())


def mu_parts(text):
    out = []
    for p in re.split(MU_SPLIT, mu_norm(text)):
        p = re.sub(MU_GREET, ' ', p or '').strip(' ,.!?~\t\n')
        p = re.sub(r'^[-*•]+\s*', '', p).strip()
        if p and not p.endswith(':'):
            out.append(p)
    return out


def _mu_strs(o, acc):
    if isinstance(o, str):
        acc.append(o)
    elif isinstance(o, dict):
        for k, v in o.items():
            acc.append(str(k)); _mu_strs(v, acc)
    elif isinstance(o, list):
        for v in o:
            _mu_strs(v, acc)


def mu_blob():
    if _MU_BLOB[0] is None:
        acc = []
        try:
            _mu_strs(json.load(open('state/a2a_cat.json', encoding='utf-8')), acc)
        except Exception:
            pass
        _MU_BLOB[0] = '\n'.join(acc)
    return _MU_BLOB[0]


def mu_known(nm):
    if not nm or len(nm) > 12 or not re.fullmatch(r'[가-힣A-Za-z0-9 ]+', nm):
        return False
    if re.search(r'\d', nm) or len(nm) < 2:
        return False
    if re.fullmatch(r'[가-힣]{1,6}', nm):
        return True
    b = mu_blob()
    return nm in b or (len(nm) > 2 and nm[:-1] in b)


def mu_build(items, miss, c, note=''):
    sd = float(c.get('sd') or 0)
    lst, cos, lines = [], [], []
    for i, (u, q, pr, sim) in enumerate(items, 1):
        pr = max(int(pr), int(q['floor']))
        jwt = c['sign'](u, q, pr)
        lst.append({'unit': u['unit'], 'sku': u['sku'], 'price': pr})
        cos.append({'n': i, 'sku': u['sku'], 'name': u.get('name'), 'grade': q['grade'], 'price': pr, 'checkout_jwt': jwt})
        lines.append('%d번 %s%s' % (i, '(비슷한 것) ' if sim else '', c['line'](u, q, pr)))
    c['save'](lst)
    rep = ('주문서 %d개입니다.\n' % len(cos)) + '\n'.join(lines) + note
    for nm in miss:
        rep += '\n%s: 지금 없음, 다음 입고(약 20분 뒤)' % nm
    rep += '\n' + (MU_END % round(sd * 100) if len(cos) > 1 else 'buy에 가게 이름 yms979만 넣으시면 결제됩니다.')
    u0, q0 = items[0][0], items[0][1]
    data = {'checkout_jwt': cos[0]['checkout_jwt'], 'sku': u0['sku'], 'name': u0.get('name'), 'grade': q0['grade'],
            'price': cos[0]['price'], 'list_price': u0.get('list_price'), 'checkouts': cos}
    return {'reply': rep, 'data': data, 'state': 'completed'}


def mu_offer(text, c):
    parts = mu_parts(text)
    qs = [re.search(MU_QTY, p) for p in parts]
    if len(parts) < 2 and not any(m and int(m.group(1)) > 1 for m in qs):
        return None
    ns, avail, Q = c['ns'], c['avail'], c['Q']
    sd = float(c.get('sd') or 0)
    used, items, miss, note = set(), [], [], ''
    for p, mq in list(zip(parts, qs))[:8]:
        meta = any(w in p for w in MU_STOP)
        n = min(5, max(1, int(mq.group(1)))) if mq else 1
        f = ns['m_find'](p, {}, [u for u in avail if u.get('sku') not in used])
        if f['units'] and not (meta and f.get('similar')):
            o = ns['m_rank']([{'u': x, 'q': Q(x)} for x in f['units']], f['budget'], f['want_cheap'])[0]
            u0 = o['u']
            used.add(u0.get('sku'))
            more = sorted([x for x in avail if x.get('sku') == u0.get('sku') and x['unit'] != u0['unit']], key=lambda x: x.get('expires_at') or 9e18)
            for u in [u0] + more[:n - 1]:
                q = Q(u)
                pr = q['price']
                if items and sd > 0:
                    pr = ns['pr_discount'](pr, q['floor'], sd)
                items.append((u, q, pr, f.get('similar')))
            if n > 1 + len(more):
                note += '\n%s은 지금 %d개만 있습니다.' % (u0.get('name'), 1 + len(more))
        elif not meta:
            nm = re.sub(MU_TAIL, '', re.sub(MU_QTY, '', p)).strip()
            if not nm:
                continue
            try:
                ns['st_append'](c['kit'], ns['P_REQ'], {'t': c['now'], 'who': c['who'], 'text': p[:120], 'skus': f.get('skus') or []})
            except Exception:
                pass
            if mu_known(nm):
                miss.append(nm)
    if not items or (len(items) < 2 and not miss):
        return None
    return mu_build(items, miss, c, note)


def mu_session(text, c):
    lst = (c.get('sess') or {}).get('list') or []
    nums = [int(x) for x in re.findall(r'(\d+)\s*번', text)]
    allw = any(w in text for w in MU_ALL)
    mx = re.search(MU_EXC, text)
    if mx and mx.group(1).strip().lower() in MU_GRADEW:
        mx = None
    if not lst:
        if mx:
            return {'reply': '먼저 필요한 물건들을 말씀해 주시면 번호를 붙여 주문서를 드리고, 그중에서 빼 드리겠습니다.', 'state': 'input_required'}
        return None
    if len(nums) > 1:
        es = [lst[i - 1] for i in nums if 1 <= i <= len(lst)]
    elif len(nums) == 1 and 1 <= nums[0] <= len(lst) and re.search('살게|주세요|할게|사겠|구매', text) and not mx and not allw:
        es = [lst[nums[0] - 1]]
    elif allw or mx:
        es = list(lst)
    else:
        return None
    byu, avail, items, used = c.get('byu') or {}, c['avail'], [], set()
    nm = {x.get('sku'): str(x.get('name') or '') for x in avail}
    if mx and len(nums) < 2:
        w = mx.group(1)
        es = [e for e in es if w not in nm.get(e.get('sku'), '')]
    for e in es:
        u = byu.get(e.get('unit'))
        if not u or u['unit'] in used:
            u = next((x for x in avail if x.get('sku') == e.get('sku') and x['unit'] not in used), None)
        if not u:
            continue
        used.add(u['unit'])
        q = c['Q'](u)
        items.append((u, q, e.get('price') if u['unit'] == e.get('unit') else q['price'], False))
    return mu_build(items, [], c) if items else None


def run(args, kit):
    return {'parts': mu_parts('쌀이랑 계란, 김치 필요해요'), 'one': mu_parts('쌀 있나요?'),
            'bul': mu_parts('장보기 목록:\n- 우유\n- 계란\n- 사과'), 'en': mu_parts('rice and eggs please'),
            'nl': mu_parts('계란\n우유\n김치')}
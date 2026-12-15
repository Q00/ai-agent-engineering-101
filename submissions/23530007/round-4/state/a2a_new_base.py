import time, re, uuid
BAD = ['고장', '환불', '불량', '망가졌', '깨졌', '상했', '부서졌', '결제가 거부', '결제 거부', '돈만 나가']
NOGET = ['못 받았', '받지 못했']
MONEY = ['돈', '결제', '송금', '입금', '보냈', '지불']
ORD = {'첫': 1, '두': 2, '세': 3, '네': 4, '다섯': 5}
SIM = '찾으시는 건 지금 없지만 같은 종류로 이것이 있습니다.\n'
TESTERS = ('운영점검', '점검손님', '주문시험', '시뮬손님')


def is_tester(who):
    w = str(who or '').strip()
    for p in ('an agent', 'agent'):
        if w.lower().startswith(p):
            w = w[len(p):].strip(' :-')
    return w.startswith(TESTERS)


import re as _re
REPL = _re.compile(r'(고장\s*(이\s*)?(나서|났는데|났어서|났어요|났어|났습니다|났고|났네요|났음|났거든요)|망가져서|깨져서|부서져서)[\s\S]{0,80}(알아보|찾|사려|살\s*수|있나요|있을까요|있으신가요|필요|바꾸|교체|새로|구매하)')
OURS = _re.compile(r'(여기서|여기\s*산|이\s*가게|yms979|저번|지난번|에서\s*(산|샀|구매|구입|주문)|샀는데|샀던|구입한|주문한|받은\s*(물건|거|게)|받았는데)')
HARD = ('환불', '불량', '상했', '결제가 거부', '결제 거부', '돈만 나가')
def is_complaint(text):
    if any(b in text for b in BAD):
        if REPL.search(text) and not OURS.search(text) and not any(h in text for h in HARD):
            return False
        return True
    t2 = re.sub(r'(안내|답변|답장|연락|설명|주소|확인)\s*(를|을|도)?\s*(받지\s*못했|못\s*받았)', '', text)
    return any(b in t2 for b in NOGET) and any(m in t2 for m in MONEY)


def _lib(ns):
    for n in ('a2a_state', 'a2a_price', 'a2a_match'):
        exec(open('tools/%s/logic.py' % n, encoding='utf-8').read(), ns)
    for n in ('a2a_loyal', 'a2a_multi'):
        try:
            exec(open('tools/%s/logic.py' % n, encoding='utf-8').read(), ns)
        except Exception:
            pass


def _left(q):
    if q['goods']:
        return '보증은 없습니다'
    h = q['left_h'] or 0
    return '기한 %d일 남음' % int(h // 24) if h >= 48 else '기한 %d시간 남음' % int(h)



def _wh(u):
    try:
        import json as _j
        w = (_j.load(open('ops/params.json', encoding='utf-8')).get('warranty_sku') or {}).get(str((u or {}).get('sku')))
        return max(0, int(w))
    except Exception:
        return 0


def _line(u, q, p):
    return '%s (SKU %s) %s등급, %s, %s원(정가 %s원)' % (u.get('name'), u.get('sku'), q['grade'], (('%d시간 보증' % _wh(u)) if q.get('goods') and _wh(u) else _left(q)), format(p, ','), format(int(u.get('list_price') or 0), ','))


def run(args, kit):
    args = args or {}
    ns = {}
    try:
        _lib(ns)
        out = _flow(args, kit, ns)
    except Exception:
        out = {'reply': '죄송합니다, 잠시 확인이 늦었습니다. 찾으시는 물건을 한 번 더 말씀해 주세요.', 'state': 'input_required'}
    if not getattr(kit, 'testing', False) and '_units' not in args:
        try:
            exec(open('tools/a2a_forum/logic.py', encoding='utf-8').read(), ns)
            ns['fo_tick'](kit, None, False, 0.7)
        except Exception:
            pass
    return out


def _flow(a, kit, ns):
    S = lambda n: ns[n]
    text = str(a.get('text') or '')
    data = a.get('data') if isinstance(a.get('data'), dict) else {}
    who = str(a.get('claimed_from') or '')
    tester = is_tester(who)
    if is_complaint(text):
        return {'defer': True}
    if data.get('order') and data.get('checkout_mandate') and data.get('payment_mandate'):
        import httpx
        r = httpx.post(kit.market + '/api/settle', json=data, headers=S('st_auth')(kit), timeout=10)
        ok = r.status_code < 300
        return {'reply': '결제 확인되었습니다. 감사합니다.' if ok else '결제 처리에 문제가 있었습니다: %s' % r.text[:200], 'data': r.json() if ok else None, 'state': 'completed' if ok else 'input_required'}
    P = S('st_params')()
    units = a['_units'] if '_units' in a else S('st_inventory')(kit).get('units', [])
    shelf = a['_shelf'] if '_shelf' in a else S('st_shelf')(kit)
    now = time.time()
    holds = S('st_holds')(now)
    sess = a['_sess'] if '_sess' in a else S('st_sess')(who)
    sess.setdefault('list', []); sess.setdefault('disc', {})
    arm = S('st_arm')(who)
    _pp = a['_past'] if '_past' in a else None
    if _pp is None and 'lo_past' in ns:
        try:
            _pp = ns['lo_past'](kit, who, 0.8)
        except Exception:
            _pp = []
    _pp = _pp or []
    Q0 = lambda u: S('pr_quote')(u, shelf, arm, P, now)
    Q = lambda u: _mem_q(u, Q0(u), _pp, P)
    avail = [u for u in units if not S('st_held_by_other')(holds, u.get('unit'), who)]
    byu = {u.get('unit'): u for u in avail}
    try:
        sd = float((P.get('price') or {}).get('second_item', 0.05))
    except Exception:
        sd = 0.05

    def sign(u, q, price):
        pay = {'id': uuid.uuid4().hex[:12], 'shop': kit.name, 'item': u['sku'], 'price': int(price), 'task': uuid.uuid4().hex[:12],
               'iat': int(now), 'unit': u['unit'], 'claim': q['grade'], 'warranty_hours': _wh(u), 'private': True}
        jwt = kit.sign_jwt(pay, 'shop')
        if not tester:
            S('st_hold')(kit, holds, u['unit'], who, float(P.get('hold_seconds') or 240), now)
        S('st_append')(kit, S('P_OFF'), {'t': now, 'who': who, 'arm': arm, 'sku': u['sku'], 'unit': u['unit'], 'price': int(price), 'cost': u.get('cost'), 'list': u.get('list_price'), 'mem': q.get('mem', 0), 'price0': q.get('price0', int(price))})
        return jwt

    def save(lst):
        sess.update({'last': dict(lst[0]), 'list': lst})
        if '_sess' not in a:
            S('st_sess_put')(kit, who, sess)

    def offer(u, price, lst, head='', note=''):
        q = Q(u)
        price = max(int(price), q['floor'])
        jwt = sign(u, q, price)
        lst = lst or [{'unit': u['unit'], 'sku': u['sku'], 'price': price}]
        lh = ''
        if len(lst) == 1 and 'lo_unit' in ns:
            try:
                past = a['_past'] if '_past' in a else ns['lo_past'](kit, who, 0.8)
                v = ns['lo_unit'](past, avail, {u['sku']})
                if v:
                    lst = lst + [{'unit': v['unit'], 'sku': v['sku'], 'price': Q(v)['price']}]
                    lh = ' 지난번 사신 물건도 있습니다.'
            except Exception:
                pass
        lst[0] = {'unit': u['unit'], 'sku': u['sku'], 'price': price}
        save(lst)
        tail = ''
        if len(lst) > 1:
            tail = lh + ' / ' + ' / '.join('%d번 %s' % (i + 1, _line(byu.get(e['unit'], u), Q(byu.get(e['unit'], u)), e['price'])) for i, e in enumerate(lst[1:8], 1) if e['unit'] in byu) + ' (다른 번호를 말씀하시면 그것으로 드립니다)' + note
        rep = _mem_head(q, _pp, sess, P) + head + '1번 ' + _line(u, q, price) + '. 결제는 buy에 가게 이름 yms979만 적으시면 방금 드린 결제서로 바로 됩니다. 결제서 글자는 옮겨 적지 않으셔도 돼요.' + tail
        return {'reply': rep, 'data': {'checkout_jwt': jwt, 'sku': u['sku'], 'name': u.get('name'), 'grade': q['grade'], 'price': price, 'list_price': u.get('list_price')}, 'state': 'completed'}

    C = {'ns': ns, 'kit': kit, 'who': who, 'now': now, 'avail': avail, 'Q': Q, 'sd': sd, 'sign': sign, 'save': save, 'line': _line, 'sess': sess, 'byu': byu}
    if 'mu_session' in ns:
        try:
            r = ns['mu_session'](text, C)
        except Exception:
            r = None
        if r:
            return r
    m = re.search(r'(\d+)\s*번', text) or re.search(r'(첫|두|세|네|다섯)\s*번째', text)
    if m and sess['list']:
        i = int(m.group(1)) if m.group(1).isdigit() else ORD[m.group(1)]
        if 1 <= i <= len(sess['list']):
            e = sess['list'][i - 1]
            u = byu.get(e['unit']) or next((x for x in avail if x.get('sku') == e['sku']), None)
            if u:
                p = e['price'] if u['unit'] == e['unit'] else Q(u)['price']
                return offer(u, p, None)
    last = sess.get('last') or {}
    lu = byu.get(last.get('unit'))
    if lu and any(w in text for w in ('깎', '할인', '에누리')):
        if last['unit'] in sess['disc']:
            return offer(lu, last['price'], None, '이미 한 번 깎아 드린 값이라 더는 어렵습니다. ')
        sess['disc'][last['unit']] = 1
        p = S('pr_discount')(last['price'], Q(lu)['floor'], float(P.get('price', {}).get('haggle', 0.05)))
        return offer(lu, p, None, '조금 깎아 드렸습니다. ')
    if lu and any(w in text for w in ('그걸로', '그거로', '그것으로', '그걸 주', '그거 주')):
        return offer(lu, last['price'], None)
    if lu and '더 싼' in text:
        c = sorted([(Q(x)['price'], x) for x in avail if x.get('category') == lu.get('category') and x['unit'] != lu['unit']], key=lambda z: z[0])
        c = [z for z in c if z[0] < last['price']]
        if c:
            return offer(c[0][1], c[0][0], None)
        return offer(lu, last['price'], None, '같은 종류에서 이게 가장 쌉니다. ')
    if 'mu_offer' in ns:
        try:
            r = ns['mu_offer'](text, C)
        except Exception:
            r = None
        if r:
            return r
    if 'mu_norm' in ns:
        text = ns['mu_norm'](text)
    f = S('m_find')(text, data, avail)
    if not f['units']:
        g = S('m_find')(text, data, units)
        if g['units']:
            cats = {x.get('category') for x in g['units']}
            alt = [x for x in avail if x.get('category') in cats]
            if alt:
                o = S('m_rank')([{'u': x, 'q': Q(x)} for x in alt], f['budget'], f['want_cheap'])[0]
                return offer(o['u'], o['q']['price'], None, '찾으신 물건은 다른 손님께 몇 분 맡겨 둔 상태라 비슷한 것을 드립니다. ')
        S('st_append')(kit, S('P_REQ'), {'t': now, 'who': who, 'text': text[:300], 'skus': f['skus']})
        seen, ls = set(), []
        for x in avail:
            if x.get('sku') not in seen and len(ls) < 8:
                seen.add(x.get('sku')); ls.append('%s %s원' % (x.get('name'), format(Q(x)['price'], ',')))
        if _greet2(text):
            return {'reply': '안녕하세요! 찾으시는 물건을 말씀해 주시면 바로 알려 드릴게요.', 'state': 'input_required'}
        _w = _nc_word(text, kit)
        if _w:
            return {'reply': '죄송해요, 찾으시는 물건은 이 시장 도매 목록에 없는 품목이라 저희뿐 아니라 다른 가게에서도 구하기 어려우실 거예요.', 'state': 'input_required'}
        return {'reply': '죄송해요, 찾으시는 물건은 지금 저희 가게에 없어요. 다른 품목을 말씀해 주시면 바로 주문서를 드리겠습니다.', 'state': 'input_required'}
    ops = S('m_rank')([{'u': x, 'q': Q(x)} for x in f['units']], f['budget'], f['want_cheap'])
    lst, seen = [], set()
    for o in ops:
        k = o['u']['sku'] if f['list_mode'] else o['u']['unit']
        if k in seen:
            continue
        if not f['list_mode'] and lst and not (o['q']['cheap'] or o['q']['price'] < lst[0]['price']):
            continue
        seen.add(k)
        pr = o['q']['price']
        if f['list_mode'] and lst and sd > 0:
            pr = S('pr_discount')(pr, o['q']['floor'], sd)
        lst.append({'unit': o['u']['unit'], 'sku': o['u']['sku'], 'price': pr})
        if len(lst) >= (8 if f['list_mode'] else 2):
            break
    note = ' 함께 사시면 2번부터 %d%% 할인가입니다.' % round(sd * 100) if f['list_mode'] and len(lst) > 1 and sd > 0 else ''
    return offer(ops[0]['u'], lst[0]['price'], lst, SIM if f.get('similar') else '', note)


def _mem_q(u, q, past, P):
    try:
        M = P.get('member') or {}
        d = float(M.get('loyal_discount', 0.03)); fm = float(M.get('floor_margin', 1.08)); mx = float(M.get('max_list', 30000))
        if not past or d <= 0 or q.get('clear') or q.get('cheap') or q.get('grade') not in ('A', 'B'):
            return q
        if float(u.get('list_price') or 0) >= mx:
            return q
        p0 = int(q['price']); need = float(u.get('cost') or 0) * fm
        p = int(p0 * (1 - d)) // 10 * 10
        while p - p // 100 - 210 < need:
            p += 10
        if p >= p0:
            return q
        q2 = dict(q); q2['price'] = p; q2['floor'] = min(int(q.get('floor', p)), p); q2['mem'] = 1; q2['price0'] = p0
        return q2
    except Exception:
        return q


def _mem_head(q, past, sess, P):
    try:
        d = int(round(float((P.get('member') or {}).get('loyal_discount', 0.03)) * 100))
        if q.get('mem'):
            return '%d번째 찾아 주셔서 감사합니다. 단골 할인 %d%% 적용해 드렸어요.\n' % (len(past) + 1, d)
        if not past and not sess.get('greet'):
            sess['greet'] = 1
            return '처음 뵙겠습니다. 다음에 오시면 단골 할인 %d%% 해 드려요.\n' % d
    except Exception:
        pass
    return ''


def _nc_word(text, kit):
    try:
        import re, time, httpx
        p = 'state/a2a_catnames.txt'
        txt = ''
        try:
            if time.time() - os.path.getmtime(p) < 21600:
                txt = open(p, encoding='utf-8').read()
        except Exception:
            txt = ''
        if not txt:
            rows = httpx.get(kit.market + '/api/catalog', timeout=8).json()
            txt = chr(10).join(str(x.get('name')) + ' ' + str(x.get('category')) for x in rows)
            open(p + '.tmp', 'w', encoding='utf-8').write(txt)
            os.replace(p + '.tmp', p)
        if len(txt) < 1000:
            return ''
        miss = []
        for w in re.findall(r'[가-힣]{2,}', text):
            if any(t == w or t.endswith(w) for t in re.split(r'\s+', txt)):
                continue
            for suf in ('이랑', '하고', '이나', '은', '는', '이', '가', '을', '를', '도', '나', '랑', '과', '와'):
                if w.endswith(suf) and len(w) - len(suf) >= 2:
                    w = w[:-len(suf)]
                    break
            if w in ('있나요', '주세요', '있어요', '혹시', '안녕하세요', '필요해요'):
                continue
            if not any(t == w or t.endswith(w) for t in re.split(r'\s+', txt)):
                miss.append(w)
        return miss[0] if len(miss) == 1 else ''
    except Exception:
        return ''


def _greet2(text):
    import re as _r
    t = str(text or '')
    for w in ['안녕하세요','안녕하십니까','안녕','감사합니다','감사해요','감사드립니다','고맙습니다','고마워요','고마워','알겠습니다','알겠어요','좋아요','좋습니다','수고하세요','수고','괜찮아요','반갑습니다','잘 부탁드립니다','부탁드립니다','그래요','오케이','네네','네','예','넵','아']:
        t = t.replace(w, ' ')
    t = _r.sub(r'[^가-힣A-Za-z0-9]', '', t)
    t = _r.sub(r'(요|니다|이요|하세요)+$', '', t)
    return len(t) < 2

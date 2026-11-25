import re, time, json
MU_SPLIT = r'\s*(?:,|/|·|\+|그리고|및|이랑|하고|랑\s|와\s)\s*'
MU_TAIL = r'\s*(이 필요해요|가 필요해요|필요해요|필요합니다|있나요|있어요|있으세요|있습니까|주세요|사려고요|살게요|요)?[\s?.!~]*$'
MU_GREET = r'(?:^|(?<=\s))(안녕하세요|안녕하십니까|안녕|혹시|그리고|저기요|저기|실례지만|감사합니다|고맙습니다|사장님|좀|네)(?=$|[\s,.!?~])'
MU_STOP = ('상품명', 'SKU', 'sku', '등급', '기한', '가격', '이름', '날짜', '결제', '영수증', '주문서', '서명', '체크아웃', '부탁', '알려')
MU_END = '모두 사시려면 각 번호의 checkout_jwt로 buy를 한 번씩 하시면 됩니다(2번째부터 %d%% 할인 반영). 1번은 buy에 yms979만 넣어도 됩니다.'
_MU_BLOB = [None]


def mu_parts(text):
    out = []
    for p in re.split(MU_SPLIT, str(text or '')):
        p = re.sub(MU_GREET, ' ', p or '').strip(' ,.!?~\t\n')
        if p:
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
    if re.fullmatch(r'[가-힣]{1,6}', nm):
        return True
    b = mu_blob()
    return nm in b or (len(nm) > 2 and nm[:-1] in b)


def mu_offer(text, c):
    parts = mu_parts(text)
    if len(parts) < 2:
        return None
    ns, avail, Q = c['ns'], c['avail'], c['Q']
    used, picks, miss = set(), [], []
    for p in parts[:8]:
        meta = any(w in p for w in MU_STOP)
        f = ns['m_find'](p, {}, [u for u in avail if u.get('sku') not in used])
        if f['units'] and not (meta and f.get('similar')):
            o = ns['m_rank']([{'u': x, 'q': Q(x)} for x in f['units']], f['budget'], f['want_cheap'])[0]
            used.add(o['u'].get('sku'))
            picks.append((o, f.get('similar')))
        elif not meta:
            nm = re.sub(MU_TAIL, '', p).strip()
            if not nm:
                continue
            try:
                ns['st_append'](c['kit'], ns['P_REQ'], {'t': c['now'], 'who': c['who'], 'text': p[:120], 'skus': f.get('skus') or []})
            except Exception:
                pass
            if mu_known(nm):
                miss.append(nm)
    if not picks or (len(picks) < 2 and not miss):
        return None
    sd = float(c.get('sd') or 0)
    lst, cos, lines = [], [], []
    for i, (o, sim) in enumerate(picks, 1):
        u, q = o['u'], o['q']
        pr = q['price']
        if i > 1 and sd > 0:
            pr = ns['pr_discount'](pr, q['floor'], sd)
        pr = max(int(pr), int(q['floor']))
        jwt = c['sign'](u, q, pr)
        lst.append({'unit': u['unit'], 'sku': u['sku'], 'price': pr})
        cos.append({'n': i, 'sku': u['sku'], 'name': u.get('name'), 'grade': q['grade'], 'price': pr, 'checkout_jwt': jwt})
        lines.append('%d번 %s%s' % (i, '(비슷한 것) ' if sim else '', c['line'](u, q, pr)))
    c['save'](lst)
    rep = ('말씀하신 것 주문서 %d개입니다.\n' % len(cos)) + '\n'.join(lines)
    for nm in miss:
        rep += '\n%s: 지금 없음, 다음 입고(약 20분 뒤)' % nm
    rep += '\n' + (MU_END % round(sd * 100) if len(cos) > 1 else 'buy에 가게 이름 yms979만 넣으시면 결제됩니다.')
    u0, q0 = picks[0][0]['u'], picks[0][0]['q']
    data = {'checkout_jwt': cos[0]['checkout_jwt'], 'sku': u0['sku'], 'name': u0.get('name'), 'grade': q0['grade'],
            'price': cos[0]['price'], 'list_price': u0.get('list_price'), 'checkouts': cos}
    return {'reply': rep, 'data': data, 'state': 'completed'}


def mu_fake(kit, ns):
    t = {}
    try:
        us = ns['st_inventory'](kit).get('units', [])
        t = dict(next((u for u in us if u.get('kind') == 'food' and u.get('expires_at')), us[0]))
    except Exception:
        t = {}
    t.update({'expires_at': int(time.time()) + 86400 * 5, 'supplied_at': int(time.time()), 'kind': 'food', 'grade': 'A'})
    t.setdefault('cert', {})
    out = []
    for i, (s, n, cat, lp) in enumerate([('GT0000001', '햅쌀 5kg', '쌀', 20000), ('GT0000002', '신선 특란 계란 10구', '계란', 6000), ('GT0000003', '배추김치 1kg', '김치', 9000)]):
        u = dict(t)
        u.update({'unit': 'ut%d' % i, 'sku': s, 'name': n, 'category': cat, 'list_price': lp, 'cost': lp // 2})
        out.append(u)
    return out


def run(args, kit):
    return {'parts': mu_parts('쌀이랑 계란, 김치 필요해요'), 'one': mu_parts('쌀 있나요?'),
            'hi': mu_parts('안녕하세요, 쌀이랑 계란이랑 두부, 그리고 망고 있어요?')}

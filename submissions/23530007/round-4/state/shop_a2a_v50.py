import re, json, time, base64, os

PF = re.compile(r'(서명|거절|다시\s*발급|다시\s*보내)')
PFR = re.compile(r'(거절\s*됐|거절\s*돼|거절\s*당|거절\s*되었|결제가\s*안\s*됐|결제가\s*안\s*된|결제가\s*안\s*돼|결제\s*안\s*됐|맞지\s*않|일치하지\s*않|서명이\s*아니|확인되지\s*않|검증\s*실패|검증이\s*실패|결제\s*실패|결제가\s*실패|다시\s*발급|다시\s*보내)')
HSH = re.compile(r'0x[0-9a-fA-F]{64}')
LAST = '결제는 buy에 가게 이름 yms979만 적으시면 방금 드린 결제서로 바로 됩니다. 결제서 글자는 옮겨 적지 않으셔도 돼요.'
SORRY = '불편을 드려 죄송합니다. 새 결제서를 드릴게요.'
SADH = '지난번엔 원하시던 걸 못 드려 죄송했어요. 오늘은 3% 더 깎아 드릴게요.'
UNMET_HEAD = ''

def is_pf(t):
    t = str(t or '')
    return bool(PFR.search(t)) and not HSH.search(t)

def last_sku(who):
    try:
        sk = None
        for l in open('state/offers.jsonl', encoding='utf-8', errors='replace').read().splitlines()[-3000:]:
            try:
                r = json.loads(l)
            except Exception:
                continue
            if r.get('who') == who and r.get('sku'):
                sk = r['sku']
        return sk
    except Exception:
        return None

def pf_reply(ns, args, kit):
    who = str(args.get('claimed_from') or '')
    t = str(args.get('text') or '')
    d = None
    cand = [PF.sub(' ', t)]
    sk = last_sku(who)
    if sk:
        cand.append(sk)
    import re as _re
    RETRY_NAMED = set(_re.findall(r'[가-힣A-Za-z0-9]{2,}', t))
    for i, c in enumerate(cand):
        try:
            r = ns['run'](dict(args, text=c), kit)
        except Exception:
            continue
        x = r.get('data') if isinstance(r, dict) else None
        if isinstance(x, dict) and x.get('checkout_jwt') and not x.get('checkouts'):
            if i == 0 and sk and not any(w in str(x.get('name') or '') for w in RETRY_NAMED):
                continue
            d = x
            break
    if not d:
        return None
    line = '%s %s등급 %s원' % (d.get('name'), d.get('grade'), format(int(d.get('price')), ','))
    return {'reply': SORRY + '\n새 결제서: ' + line + '\n' + LAST, 'data': d, 'state': 'completed'}

def load():
    ns = {'__name__': 'shop_a2a_v40'}
    exec(open('state/shop_a2a_v40.py', encoding='utf-8').read(), ns)
    return ns

def pm_prom(who, path='state/promises.json'):
    try:
        c = json.load(open(path, encoding='utf-8')).get('customers', {}).get(who)
        return [e for e in c if isinstance(e, dict)] if c else []
    except Exception:
        return []

def pm_sad(who, path='state/promises.json'):
    try:
        return who in (json.load(open(path, encoding='utf-8')).get('sad') or {})
    except Exception:
        return False

def pm_cfg():
    try:
        p = json.load(open('ops/params.json', encoding='utf-8')).get('promise', {})
        return float(p.get('discount', 0.03)), float(p.get('floor_margin', 1.02))
    except Exception:
        return 0.03, 1.02

def pm_cost(unit):
    try:
        for l in reversed(open('state/offers.jsonl', encoding='utf-8', errors='replace').read().splitlines()[-2000:]):
            try:
                r = json.loads(l)
            except Exception:
                continue
            if r.get('unit') == unit and r.get('cost') is not None:
                return float(r['cost'])
    except Exception:
        pass
    return None

def pm_price(price, cost, disc, fm):
    p = int(round(price * (1 - disc) / 10.0) * 10)
    while p - p // 100 - 210 < cost * fm:
        p += 10
        if p > price:
            return None
    return p if p < price else None

def pm_dec(jwt):
    s = jwt.split('.')
    return json.loads(base64.urlsafe_b64decode(s[1] + '=' * (-len(s[1]) % 4)).decode('utf-8'))

def pm_cut(jwt, kit, who, args):
    """-> (newjwt, old, new, sku, grade) or None"""
    disc, fm = pm_cfg()
    pl = pm_dec(jwt)
    if pl.get('claim') not in ('A', 'B', None):
        return None
    cost = pm_cost(pl.get('unit'))
    if cost is None:
        return None
    old = int(pl.get('price'))
    np_ = pm_price(old, cost, disc, fm)
    if not np_:
        return None
    pl['price'] = np_
    if not kit.testing:
        try:
            row = {'t': int(time.time()), 'who': who, 'prm': 1, 'sku': pl.get('item'), 'unit': pl.get('unit'),
                   'price': np_, 'cost': cost, 'grade': pl.get('claim'), 'q': str(args.get('text') or '')[:120]}
            with open('state/offers.jsonl', 'a', encoding='utf-8') as f:
                f.write(json.dumps(row, ensure_ascii=False) + '\n')
        except Exception:
            pass
    return kit.sign_jwt(pl, 'shop'), old, np_

def pm_apply(r, prom, kit, args, who, extra=None, sad=False):
    d = r.get('data') if isinstance(r, dict) else None
    ent = prom[0] if prom else {}
    word = ent.get('word') or ent.get('name') or '물건'
    text = str(r.get('reply') or '')
    cs = (d.get('checkouts') if isinstance(d, dict) else None) or []
    ok = isinstance(d, dict) and d.get('checkout_jwt') and len(cs) <= 1
    got = bool(ok and ent.get('can') and ent.get('sku') and d.get('sku') == ent.get('sku') and d.get('grade') in ('A', 'B'))
    cut = False
    if isinstance(d, dict) and d.get('checkout_jwt'):
        nd = dict(d)
        first = None
        if len(cs) > 1:
            ncs = []
            for c in cs:
                c = dict(c) if isinstance(c, dict) else c
                try:
                    x = pm_cut(c['checkout_jwt'], kit, who, args)
                except Exception:
                    x = None
                if x:
                    c['checkout_jwt'], c['price'] = x[0], x[2]
                    text = text.replace(format(x[1], ',') + '원', format(x[2], ',') + '원').replace(str(x[1]) + '원', str(x[2]) + '원')
                    cut = True
                ncs.append(c)
            nd['checkouts'] = ncs
            if ncs and isinstance(ncs[0], dict):
                nd['checkout_jwt'], nd['price'] = ncs[0].get('checkout_jwt'), ncs[0].get('price')
        elif d.get('grade') in ('A', 'B'):
            x = pm_cut(d['checkout_jwt'], kit, who, args)
            if x:
                cut = True
                nd['checkout_jwt'], nd['price'] = x[0], x[2]
                if cs and isinstance(cs[0], dict):
                    c0 = dict(cs[0])
                    c0['price'], c0['checkout_jwt'] = x[2], x[0]
                    nd['checkouts'] = [c0]
                text = text.replace(format(x[1], ',') + '원', format(x[2], ',') + '원').replace(str(x[1]) + '원', str(x[2]) + '원')
        if cut:
            r = dict(r, data=nd)
    if sad:
        head = SADH
    elif got:
        head = '기다리게 해서 죄송합니다. 약속드린 %s 들어왔어요. 죄송한 마음에 3%% 더 깎아 드렸어요.' % word
    elif extra:
        head = '기다리게 해서 죄송합니다. 약속드린 %s 들어왔어요.' % word + (' 물으신 물건은 3% 더 깎아 드렸어요.' if cut else '')
    else:
        head = UNMET_HEAD
    if extra:
        text = text + '\n' + extra
    return dict(r, reply=(head + '\n' + text) if head else text)

def pm_run(ns, args, kit):
    who = str(args.get('claimed_from') or '')
    prom = pm_prom(who)
    if not prom:
        if pm_sad(who):
            r = ns['run'](args, kit)
            if not isinstance(r, dict) or r.get('defer') or not r.get('reply'):
                return None
            return pm_apply(r, [], kit, args, who, None, True)
        return None
    prom.sort(key=lambda e: 0 if e.get('sku') else 1)
    ent = prom[0]
    r = ns['run'](args, kit)
    if not isinstance(r, dict) or r.get('defer') or not r.get('reply'):
        return None
    extra = None
    rd = r.get('data')
    if ent.get('can') and ent.get('sku') and not (isinstance(rd, dict) and rd.get('sku') == ent['sku']):
        try:
            r0 = ns['run'](dict(args, text=ent['sku']), kit)
            x = r0.get('data') if isinstance(r0, dict) else None
            if isinstance(x, dict) and x.get('checkout_jwt') and x.get('grade') in ('A', 'B') and x.get('sku') == ent['sku']:
                extra = '약속드린 %s도 들어왔어요: %s %s등급 %s원. 원하시면 말씀해 주세요.' % (ent.get('word') or x.get('name'), x.get('name'), x.get('grade'), format(int(x.get('price')), ','))
        except Exception:
            extra = None
    return pm_apply(r, prom, kit, args, who, extra)

MEM = 'state/price_mem.json'

def mem_load():
    try:
        m = json.load(open(MEM, encoding='utf-8'))
        return m if isinstance(m, dict) else {}
    except Exception:
        return {}

def mem_save(m, now):
    try:
        m = {k: v for k, v in m.items() if isinstance(v, list) and len(v) == 2 and now - v[0] < 86400}
        json.dump(m, open(MEM + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False)
        os.replace(MEM + '.tmp', MEM)
    except Exception:
        pass

def mem_apply0(r, kit, who, mem, now):
    d = r.get('data') if isinstance(r, dict) else None
    if not isinstance(d, dict) or not d.get('checkout_jwt') or not who:
        return r
    text = str(r.get('reply') or '')
    cs = d.get('checkouts') or None
    lst = cs if cs else [d]
    newl = []
    changed = False
    for c in lst:
        try:
            pl = pm_dec(c['checkout_jwt'])
            key = who + '|' + str(pl.get('item'))
            p = int(pl['price'])
            m = mem.get(key)
            if m and now - m[0] < 86400 and p > m[1]:
                cost = pm_cost(pl.get('unit'))
                if cost is not None and m[1] - m[1] // 100 - 210 >= cost:
                    pl['price'] = m[1]
                    c = dict(c)
                    c['checkout_jwt'] = kit.sign_jwt(pl, 'shop')
                    c['price'] = m[1]
                    text = text.replace(format(p, ',') + '원', format(m[1], ',') + '원').replace(str(p) + '원', str(m[1]) + '원')
                    p = m[1]
                    changed = True
            mem[key] = [now, p]
        except Exception:
            pass
        newl.append(c)
    if changed:
        nd = dict(d)
        if cs:
            nd['checkouts'] = newl
        nd['checkout_jwt'], nd['price'] = newl[0]['checkout_jwt'], newl[0]['price']
        r = dict(r, data=nd, reply=text)
    return r


def qm_lower(r, kit, who, mem, now):
    # QUOTED_LINE_MEM
    d = r.get('data') if isinstance(r, dict) else None
    if not isinstance(d, dict) or not d.get('checkout_jwt') or not who:
        return r
    cs = d.get('checkouts') or None
    lst = cs if cs else [d]
    text = str(r.get('reply') or '')
    newl = []
    changed = False
    pre = 'Q\t' + who + '\t'
    for c in lst:
        try:
            pl = pm_dec(c['checkout_jwt'])
            p = int(pl['price'])
            nm = str(c.get('name') or d.get('name') or '')
            gr = str(pl.get('claim') or '')
            best = None
            for k, m in mem.items():
                if k.startswith(pre) and isinstance(m, list) and len(m) == 2 and now - m[0] < 86400:
                    parts = k.split('\t')
                    if len(parts) == 4 and parts[3] == gr and len(parts[2]) >= 2 and nm and (nm.startswith(parts[2]) or parts[2].startswith(nm)):
                        if best is None or m[1] < best:
                            best = m[1]
            if best is not None and p > best:
                cost = pm_cost(pl.get('unit'))
                if cost is not None and best - best // 100 - 210 >= cost:
                    pl['price'] = best
                    c = dict(c)
                    c['checkout_jwt'] = kit.sign_jwt(pl, 'shop')
                    c['price'] = best
                    text = text.replace(format(p, ',') + '원', format(best, ',') + '원').replace(str(p) + '원', str(best) + '원')
                    changed = True
        except Exception:
            pass
        newl.append(c)
    if changed:
        nd = dict(d)
        if cs:
            nd['checkouts'] = newl
        nd['checkout_jwt'], nd['price'] = newl[0]['checkout_jwt'], newl[0]['price']
        r = dict(r, data=nd, reply=text)
    return r

def qm_rec(r, who, mem, now):
    import re as _re
    if not isinstance(r, dict) or not who:
        return
    text = str(r.get('reply') or '')
    for mt in _re.finditer(r'^\s*\d+\)\s*(.+?)[\s·,]*([ABC])등급.*?([\d,]+)원', text, _re.M):
        try:
            nm = mt.group(1).strip()
            pr = int(mt.group(3).replace(',', ''))
            k = 'Q\t' + who + '\t' + nm + '\t' + mt.group(2)
            o = mem.get(k)
            if o and now - o[0] < 86400 and o[1] < pr:
                continue
            mem[k] = [now, pr]
        except Exception:
            pass

QMF = 'state/quoted_mem.json'

def qmem_load():
    try:
        m = json.load(open(QMF, encoding='utf-8'))
        return m if isinstance(m, dict) else {}
    except Exception:
        return {}

def qmem_save(m, now):
    try:
        m = {k: v for k, v in m.items() if isinstance(v, list) and len(v) == 2 and now - v[0] < 86400}
        json.dump(m, open(QMF + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False)
        os.replace(QMF + '.tmp', QMF)
    except Exception:
        pass

def mem_apply(r, kit, who, mem, now):
    qm = mem if kit.testing else qmem_load()
    try:
        r = qm_lower(r, kit, who, qm, now)
    except Exception:
        pass
    r = mem_apply0(r, kit, who, mem, now)
    try:
        qm_rec(r, who, qm, now)
    except Exception:
        pass
    if not kit.testing:
        qmem_save(qm, now)
    return r

def run0(args, kit):
    if isinstance(args, dict) and '_pmt' in args:
        global pm_cost
        pm_cost = lambda u: 100.0
        out = {}
        for n in (1, 2):
            cs = []
            for i in range(n):
                pl = {'unit': 'u%d' % i, 'price': 1000, 'item': 'S%d' % i, 'claim': 'A'}
                cs.append({'sku': 'S%d' % i, 'price': 1000, 'checkout_jwt': kit.sign_jwt(pl, 'shop')})
            d = {'checkout_jwt': cs[0]['checkout_jwt'], 'sku': 'S0', 'grade': 'A', 'price': 1000, 'checkouts': cs}
            r = pm_apply({'reply': 'x 1,000원', 'data': d}, [], kit, {'text': 't'}, 'z', None, True)
            out[n] = [c['price'] for c in r['data']['checkouts']]
        return out
    ns = load()
    try:
        if isinstance(args, dict) and is_pf(args.get('text')):
            r = pf_reply(ns, args, kit)
            if r:
                return r
    except Exception:
        pass
    try:
        if isinstance(args, dict):
            r = pm_run(ns, args, kit)
            if r:
                return r
    except Exception:
        pass
    return ns['run'](args, kit)


def _ff_apply(r, args, kit):
    # FEELFIX38015
    who = str(args.get('claimed_from') or '') if isinstance(args, dict) else ''
    if not who or not isinstance(r, dict) or r.get('defer'):
        return r
    rep = str(r.get('reply') or '')
    d = r.get('data')
    if not rep or (isinstance(d, dict) and d.get('checkout_jwt')):
        return r
    now = time.time()
    try:
        m = json.load(open('state/ff_last.json', encoding='utf-8'))
        if not isinstance(m, dict):
            m = {}
    except Exception:
        m = {}
    key = rep.strip()[:80]
    p = m.get(who)
    out = r
    if isinstance(p, list) and len(p) == 2 and now - float(p[0]) < 1800 and p[1] == key:
        out = {'reply': '말씀하신 물건은 지금 저희 가게에 없어요. 필요한 다른 물건을 말씀해 주세요.', 'state': 'input_required'}
        key = out['reply'][:80]
    m[who] = [now, key]
    m = dict(sorted(m.items(), key=lambda kv: -float(kv[1][0]))[:300])
    if not kit.testing:
        try:
            import os
            open('state/ff_last.tmp', 'w', encoding='utf-8').write(json.dumps(m, ensure_ascii=False))
            os.replace('state/ff_last.tmp', 'state/ff_last.json')
        except Exception:
            pass
    return out

def run(args, kit):
    if isinstance(args, dict) and '_memt' in args:
        global pm_cost
        pm_cost = lambda u: 100.0
        now = 1000000
        pl = {'unit': 'u', 'price': 1000, 'item': 'S', 'claim': 'A'}
        c = {'sku': 'S', 'price': 1000, 'checkout_jwt': kit.sign_jwt(pl, 'shop')}
        d = {'checkout_jwt': c['checkout_jwt'], 'sku': 'S', 'grade': 'A', 'price': 1000, 'checkouts': [c]}
        mem = {'z|S': [now - 100, 900]}
        r = mem_apply({'reply': 'x 1,000원', 'data': d}, kit, 'z', mem, now)
        a = (r['data']['price'], pm_dec(r['data']['checkout_jwt'])['price'], '900원' in r['reply'])
        mem2 = {'z|S': [now - 100, 50]}
        r = mem_apply({'reply': 'x 1,000원', 'data': d}, kit, 'z', mem2, now)
        b = r['data']['price']
        mem3 = {'z|S': [now - 90000, 900]}
        r = mem_apply({'reply': 'x', 'data': d}, kit, 'z', mem3, now)
        return {'held': a, 'below_cost': b, 'old': r['data']['price']}
    r = run0(args, kit)
    try:
        r = _ff_apply(r, args, kit)
    except Exception:
        pass
    try:
        who = str(args.get('claimed_from') or '') if isinstance(args, dict) else ''
        if isinstance(r, dict) and who and not r.get('defer'):
            now = int(time.time())
            mem = mem_load()
            r = mem_apply(r, kit, who, mem, now)
            if not kit.testing:
                mem_save(mem, now)
    except Exception:
        pass
    return r
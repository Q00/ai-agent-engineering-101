import json, time, hashlib, base64

def _inv():
    try:
        d = json.load(open('state/a2a_inv.json', encoding='utf-8'))
        if isinstance(d, dict):
            d = d.get('units') or []
        return [u for u in d if isinstance(u, dict)]
    except Exception:
        return []

def sg_apply(r, kit, who, units=None, hint=None):
    if not isinstance(r, dict) or r.get('defer') or not who:
        return r
    d = r.get('data')
    rep = str(r.get('reply') or '')
    if not isinstance(d, dict) or not d.get('checkout_jwt') or '죄송해요' in rep or '[추천]' in rep:
        return r
    if hint is None:
        hint = json.load(open('state/cust_hint.json', encoding='utf-8'))
    if (hint.get('arm') or {}).get(who) != 1:
        return r
    h = (hint.get('house') or {}).get(who)
    cats = (hint.get('suggest') or {}).get(h) or []
    if not cats:
        return r
    units = units if units is not None else _inv()
    asked = set()
    for c in (d.get('checkouts') or [d]):
        asked.add(c.get('sku'))
    acat = set(u.get('category') for u in units if u.get('sku') in asked)
    now = time.time()
    best = None
    for cat in cats:
        if cat in acat:
            continue
        for u in units:
            if u.get('category') != cat or u.get('grade') not in ('A', 'B') or u.get('sku') in asked:
                continue
            try:
                if str(u.get('expires_at') or '') and float(u['expires_at']) - now < 86400:
                    continue
            except Exception:
                pass
            if best is None or (u['grade'], ) < (best['grade'], ):
                best = u
        if best:
            break
    if not best:
        return r
    try:
        pr = int(best.get('price') or 0)
    except Exception:
        pr = 0
    if not pr:
        try:
            lp = int(best.get('list_price') or 0)
            pr = int(round(lp * (0.84 if best['grade'] == 'A' else 0.72) / 10.0) * 10)
        except Exception:
            return r
    line = '[추천] %s (%s등급, %s원)' % (best.get('name'), best.get('grade'), format(pr, ','))
    lines = rep.split('\n')
    lines.insert(max(len(lines) - 1, 0), line)
    if not kit.testing:
        try:
            with open('state/suggest_log.jsonl', 'a', encoding='utf-8') as f:
                f.write(json.dumps({'t': int(now), 'who': who, 'house': h, 'sku': best.get('sku')}, ensure_ascii=False) + '\n')
        except Exception:
            pass
    return dict(r, reply='\n'.join(lines))

def silent(r, args, kit, on=None, sw=None):
    if not isinstance(r, dict) or r.get('defer'):
        return r
    if on is None:
        try:
            on = bool(((json.load(open('ops/params.json', encoding='utf-8')).get('reply') or {}).get('silent') or {}).get('on'))
        except Exception:
            on = False
    if not on:
        return r
    d = r.get('data')
    if isinstance(d, dict) and (d.get('checkout_jwt') or d.get('checkouts')):
        return r
    rep = str(r.get('reply') or '')
    if sw is None:
        try:
            sw = ((json.load(open('ops/params.json', encoding='utf-8')).get('reply') or {}).get('silent') or {}).get('skip_words') or []
        except Exception:
            sw = []
    if isinstance(sw, str):
        sw = [sw]
    both = str((args or {}).get('text') or '') + ' ' + rep
    if any(isinstance(w, str) and w and w in both for w in sw):
        return r
    if not ('없' in rep or '들여오' in rep or '자주 찾는 물건이 아니' in rep):
        return r
    if any(w in rep for w in ('들여 둘', '들여 놓', '매입', '약속', '결제', '환불', '보증', '3%')):
        return r
    who = str((args or {}).get('claimed_from') or '')
    if who.startswith('운영점검-침묵'):
        sil = True
    elif who and not who.startswith('운영점검') and not who.startswith('주문시험'):
        sil = int(hashlib.md5(who.encode('utf-8')).hexdigest(), 16) % 2 == 0
    else:
        return r
    if not kit.testing:
        try:
            with open('state/silent_log.jsonl', 'a', encoding='utf-8') as f:
                f.write(json.dumps({'t': int(time.time()), 'who': who, 'q': str((args or {}).get('text') or '')[:120], 'orig': rep[:200], 'arm': 'silent' if sil else 'answer'}, ensure_ascii=False) + '\n')
        except Exception:
            pass
    if sil:
        return {'reply': ' ', 'state': 'completed'}
    return r

def _b64d(s):
    s += '=' * (-len(s) % 4)
    return json.loads(base64.urlsafe_b64decode(s.encode()).decode('utf-8'))

def pm_apply(r, kit, who, units=None, mem=None, now=None):
    if not isinstance(r, dict) or r.get('defer') or not who:
        return r
    d = r.get('data')
    if not isinstance(d, dict):
        return r
    now = now or time.time()
    if mem is None:
        try:
            mem = json.load(open('state/price_mem.json', encoding='utf-8'))
            if not isinstance(mem, dict):
                mem = {}
        except Exception:
            mem = {}
    units = units if units is not None else _inv()
    cost = {str(u.get('unit')): u.get('cost') for u in units}
    rep = str(r.get('reply') or '')
    items = [d] + [c for c in (d.get('checkouts') or []) if isinstance(c, dict) and c is not d]
    changed = False
    for c in items:
        jw = c.get('checkout_jwt')
        if not jw:
            continue
        try:
            pl = _b64d(jw.split('.')[1])
            pr = int(pl.get('price'))
            sku = str(pl.get('item') or c.get('sku') or '')
            key = who + '|' + sku
            ent = mem.get(key)
            fin, t0 = pr, now
            if isinstance(ent, list) and len(ent) == 2 and now - float(ent[1]) < 86400:
                last = int(ent[0])
                cs = cost.get(str(pl.get('unit')))
                if last < pr and cs is not None and last - last // 100 - 210 >= float(cs):
                    pl['price'] = last
                    c['checkout_jwt'] = kit.sign_jwt(pl, 'shop')
                    if 'price' in c:
                        c['price'] = last
                    rep = rep.replace(format(pr, ',') + '원', format(last, ',') + '원')
                    fin, t0 = last, float(ent[1])
                    changed = True
                elif last < pr:
                    pass
                else:
                    t0 = now
            mem[key] = [fin, t0]
        except Exception:
            continue
    if not kit.testing:
        try:
            for k in [k for k, v in mem.items() if not isinstance(v, list) or now - float(v[1]) > 86400]:
                del mem[k]
            with open('state/price_mem.tmp', 'w', encoding='utf-8') as f:
                json.dump(mem, f, ensure_ascii=False)
            import os
            os.replace('state/price_mem.tmp', 'state/price_mem.json')
        except Exception:
            pass
    return dict(r, reply=rep) if changed else r

def run(args, kit):
    if isinstance(args, dict) and '_pmt' in args:
        import types
        k = types.SimpleNamespace(testing=True, sign_jwt=lambda p, role: 'h.' + base64.urlsafe_b64encode(json.dumps(p).encode()).decode().rstrip('=') + '.s')
        def mk(price):
            p = {'item': 'S1', 'price': price, 'unit': 'u1'}
            return {'reply': 'X %s원\nbuy' % format(price, ','), 'data': {'checkout_jwt': k.sign_jwt(p, 'shop'), 'sku': 'S1', 'price': price}, 'state': 'completed'}
        u = [{'unit': 'u1', 'cost': 1000}]
        m = {'w|S1': [3950, time.time()]}
        r = pm_apply(mk(4080), k, 'w', u, m)
        pl = _b64d(r['data']['checkout_jwt'].split('.')[1])
        m2 = {'w|S1': [3950, time.time()]}
        r2 = pm_apply(mk(3500), k, 'w', u, m2)
        m3 = {'w|S1': [1100, time.time()]}
        r3 = pm_apply(mk(4080), k, 'w', u, m3)
        return {'held': pl['price'] == 3950 and '3,950원' in r['reply'], 'lower': m2['w|S1'][0] == 3500,
                'floor': _b64d(r3['data']['checkout_jwt'].split('.')[1])['price'] == 4080}
    if isinstance(args, dict) and '_sugt' in args:
        u = [{'sku': 'A1', 'name': '총각김치', 'category': '김치', 'grade': 'A', 'list_price': 10000},
             {'sku': 'B1', 'name': '식빵', 'category': '빵', 'grade': 'B', 'list_price': 5000}]
        r = {'reply': '총각김치 A 8,400원\n결제는 buy', 'data': {'checkout_jwt': 'x', 'sku': 'A1'}, 'state': 'completed'}
        h = {'arm': {'w': 1}, 'house': {'w': '부부'}, 'suggest': {'부부': ['빵']}}
        o = sg_apply(r, kit, 'w', u, h)['reply']
        o0 = sg_apply(r, kit, 'z', u, h)['reply']
        return {'with': o, 'none': o0 == r['reply']}
    if isinstance(args, dict) and '_silt' in args:
        r = {'reply': '죄송해요, 찾으시는 물건은 저희 가게에 없어요.', 'state': 'input_required'}
        a = {'claimed_from': '운영점검-침묵1', 'text': 'x'}
        r2 = {'reply': '있어요 결제', 'data': {'checkout_jwt': 'x'}}
        q1 = {'reply': '죄송해요, 망고는 자주 찾는 물건이 아니라 바로 들여오기는 어려워요.', 'state': 'input_required'}
        q3 = {'reply': '다음에 들여 둘게요. 없어요 3% 더', 'state': 'input_required'}
        rq = {'reply': '죄송해요, 새청무쌀은 저희 가게에 없어요.', 'state': 'input_required'}
        aq = {'claimed_from': '운영점검-침묵1', 'text': '새청무쌀 있어요?'}
        return {'sil': silent(r, a, kit, True, []), 'off': silent(r, a, kit, False) == r,
                'co': silent(r2, a, kit, True) == r2,
                'ops': silent(r, {'claimed_from': '운영점검-가족'}, kit, True, []) == r,
                'q1': silent(q1, a, kit, True, []).get('reply') == ' ',
                'q3': silent(q3, a, kit, True, []) == q3,
                'skip': silent(rq, aq, kit, True, ['쌀']) == rq,
                'noskip': silent(rq, aq, kit, True, []).get('reply') == ' '}
    ns = {'__name__': 'shop_a2a_v50'}
    exec(open('state/shop_a2a_v50.py', encoding='utf-8').read(), ns)
    r = ns['run'](args, kit)
    who = str(args.get('claimed_from') or '') if isinstance(args, dict) else ''
    try:
        r = sg_apply(r, kit, who)
    except Exception:
        pass
    try:
        r = pm_apply(r, kit, who)
    except Exception:
        pass
    try:
        r = silent(r, args, kit)
    except Exception:
        pass
    return r
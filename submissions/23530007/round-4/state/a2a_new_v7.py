import json, time, uuid, re, os
exec(open('state/a2a_new_base.py', encoding='utf-8').read(), globals())
_bflow = _flow
_brun = run
NO = '죄송합니다, 찾으시는 물건은 지금 없습니다'
KW = ('null', 'grade', '인증', '등급', '기한', '수량', '용량', '포장', '규격', '주문서', 'checkout', '결제서')
RF = 'state/a2a_reoffer.json'

def _ts(e):
    try:
        return float(e)
    except Exception:
        from datetime import datetime
        return datetime.fromisoformat(str(e).strip().replace('Z', '+00:00')).timestamp()

def _lastoff(who, now):
    try:
        with open('state/offers.jsonl', encoding='utf-8') as f:
            ls = f.readlines()[-3000:]
    except Exception:
        return None
    for l in reversed(ls):
        try:
            o = json.loads(l)
        except Exception:
            continue
        if isinstance(o, dict) and o.get('who') == who:
            try:
                return o if now - float(o.get('t') or 0) <= 600 else None
            except Exception:
                return None
    return None

def _rd():
    try:
        d = json.load(open(RF, encoding='utf-8'))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}

def _wr(kit, d):
    if getattr(kit, 'testing', False):
        return
    try:
        d = {k: v for k, v in d.items() if time.time() - float(v) < 86400}
        tmp = RF + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f)
        os.replace(tmp, RF)
    except Exception:
        pass

def _gline(u, g, now):
    try:
        ex = _ts(u.get('expires_at'))
        su = _ts(u.get('supplied_at'))
        S, L = int((ex - su) / 3600), int((ex - now) / 3600)
        return '식품 인증서의 grade 칸은 시장이 비워 둡니다. 등급은 남은 기한 비율로 정해집니다(80%% 이상 A, 45%% 이상 B): 이 물건은 유통 %d시간 중 %d시간 남아 %s등급입니다.' % (S, L, g)
    except Exception:
        return '이 물건은 지금 %s등급입니다.' % g

def _fix(a, kit, ns, r):
    text = str(a.get('text') or '')
    who = str(a.get('claimed_from') or '')
    now = time.time()
    units = a['_units'] if '_units' in a else ns['st_inventory'](kit).get('units', [])
    P = ns['st_params']()
    shelf = a['_shelf'] if '_shelf' in a else ns['st_shelf'](kit)
    arm = ns['st_arm'](who)
    Q = lambda u: ns['pr_quote'](u, shelf, arm, P, now)
    holds = ns['st_holds'](now)
    avail = [u for u in units if not ns['st_held_by_other'](holds, u.get('unit'), who)]
    lo = a['_last'] if '_last' in a else _lastoff(who, now)
    if lo and any(k in text.lower() for k in KW):
        done = _rd()
        key = '%s|%s' % (who, lo.get('unit'))
        u = next((x for x in avail if x.get('unit') == lo.get('unit')), None)
        if u and key not in done:
            q = Q(u)
            price = max(int(lo.get('price') or q['price']), int(q['floor']))
            pay = {'id': uuid.uuid4().hex, 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u['sku'], 'price': price, 'task': uuid.uuid4().hex,
                   'currency': 'credits', 'iat': int(now), 'unit': u['unit'], 'cert': u.get('cert'), 'claim': q['grade'], 'warranty_hours': _wh(u), 'private': True}
            jwt = kit.sign_jwt(pay, 'shop')
            if not is_tester(who):
                ns['st_hold'](kit, holds, u['unit'], who, float(P.get('hold_seconds') or 240), now)
            ns['st_append'](kit, ns['P_OFF'], {'t': now, 'who': who, 'arm': arm, 'sku': u['sku'], 'unit': u['unit'], 'price': price, 'cost': u.get('cost'), 'list': u.get('list_price'), 'q': text[:120], 'grade': q['grade'], 'why': 'reoffer'})
            done[key] = now
            _wr(kit, done)
            rep = _gline(u, q['grade'], now) + '\n1번 ' + _line(u, q, price) + '. buy에 가게 이름 yms979만 넣으시면 결제됩니다.'
            return {'reply': rep, 'data': {'checkout_jwt': jwt, 'sku': u['sku'], 'name': u.get('name'), 'grade': q['grade'], 'price': price, 'list_price': u.get('list_price')}, 'state': 'completed'}
    top = ((P.get('depth') or {}).get('top_fresh')) or []
    def rel(u):
        return any(w and w in text for w in re.split(r'[/ ,]', str(u.get('category') or '')) if len(w) >= 2)
    ab = [u for u in avail if str(u.get('grade')) in ('A', 'B')]
    order = [u for u in avail if rel(u)] + [u for u in ab if u.get('sku') in top] + ab
    seen, ls = set(), []
    for x in order:
        if x.get('sku') not in seen and len(ls) < 6:
            seen.add(x.get('sku'))
            ls.append('%s %s등급 %s원' % (x.get('name'), x.get('grade'), format(Q(x)['price'], ',')))
    if ls:
        r['reply'] = NO + '. 있는 것: ' + ', '.join(ls)
    return r

def _flow6(a, kit, ns):
    r = _bflow(a, kit, ns)
    try:
        if isinstance(r, dict) and str(r.get('reply', '')).startswith(NO):
            return _fix(a, kit, ns, r)
    except Exception:
        pass
    return r

PE = {}
try:
    exec(open('tools/a2a_persona/logic.py', encoding='utf-8').read(), PE)
except Exception:
    PE = {}

def _flow(a, kit, ns):
    if 'pe_apply' in PE:
        return PE['pe_apply'](a, kit, ns, _flow6)
    return _flow6(a, kit, ns)

def run(args, kit):
    return _brun(args, kit)

import json, os, time, re, uuid, datetime
try:
    import httpx
except Exception:
    httpx = None
DLOG = 'state/dum_log.jsonl'; DOF = 'state/dum_offer.json'
DMEM = {}

def du_cfg(P=None):
    if P is None:
        try: P = json.load(open('ops/params.json', encoding='utf-8'))
        except Exception: P = {}
    d = P.get('dum') if isinstance(P, dict) and isinstance(P.get('dum'), dict) else {}
    def g(k, v):
        x = d.get(k, v)
        return x if isinstance(x, (int, float)) and not isinstance(x, bool) else v
    return {'on': bool(d.get('on', False)), 'price': int(g('price', 100)), 'h': float(g('max_hours_left', 6)), 'cost': float(g('max_cost', 6000)), 'n': int(g('per_customer_per_day', 1))}

def _load(kit):
    if kit.testing: return DMEM.setdefault('of', {})
    try:
        o = json.load(open(DOF, encoding='utf-8'))
        return o if isinstance(o, dict) else {}
    except Exception: return {}

def _save(kit, o):
    if kit.testing: DMEM['of'] = o; return
    now = time.time()
    o = {k: v for k, v in o.items() if isinstance(v, dict) and (now - float(v.get('t', 0)) < 86400 or v.get('acc_day'))}
    tmp = DOF + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(o, f, ensure_ascii=False)
    os.replace(tmp, DOF)

def _log(kit, row):
    if kit.testing: DMEM.setdefault('log', []).append(row); return
    with open(DLOG, 'a', encoding='utf-8') as f: f.write(json.dumps(row, ensure_ascii=False) + '\n')

def _day(t):
    return datetime.datetime.utcfromtimestamp(t + 9 * 3600).strftime('%Y-%m-%d')

def _units(kit, units):
    if units is not None: return units
    if kit.testing or httpx is None: return []
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=1.5)
    return r.json().get('units') or []

def _left(u, now):
    try: return (float(u.get('expires_at')) - now) / 3600.0
    except Exception: return None

def _chosen(args, r):
    s = json.dumps([args.get('data'), (r or {}).get('data')], ensure_ascii=False, default=str)
    return set(re.findall(r'G[0-9a-f]{8}', s)) | set(re.findall(r'"sku": "([^"]+)"', s))

def du_after(args, kit, r, units=None):
    if not isinstance(r, dict) or r.get('defer'): return r
    c = du_cfg(args.get('_cfg'))
    if not c['on']: return r
    d = r.get('data') if isinstance(r.get('data'), dict) else {}
    ad = args.get('data') if isinstance(args.get('data'), dict) else {}
    paid = 'payment_mandate' in ad and r.get('state') == 'completed'
    if not (d.get('checkout_jwt') or d.get('checkouts') or paid): return r
    who = str(args.get('claimed_from') or '')
    if not who: return r
    now = time.time(); of = _load(kit); me = of.get(who) or {}
    if me.get('acc_day') == _day(now) and int(me.get('acc_n', 0)) >= c['n']: return r
    if me.get('unit') and now - float(me.get('t', 0)) < 240: return r
    busy = {v.get('unit') for k, v in of.items() if k != who and isinstance(v, dict) and now - float(v.get('t', 0)) < 240}
    skip = _chosen(args, r); best = None
    for u in _units(kit, units):
        h = _left(u, now)
        if h is None or h <= 0.34 or h > c['h'] or u.get('kind') == 'goods': continue
        if float(u.get('cost') or 0) > c['cost'] or u.get('sku') in skip or u.get('unit') in busy: continue
        if best is None or int(u.get('list_price') or 0) > int(best[0].get('list_price') or 0): best = (u, h)
    if not best: return r
    u, h = best
    hh = datetime.datetime.utcfromtimestamp(float(u['expires_at']) + 9 * 3600).strftime('%H:%M')
    line = '\n덤으로 %s(%s등급, 오늘 %s까지, %.1f시간 남음) %d원에 드려요. 원하시면 "덤"이라고 해 주세요.' % (u.get('name'), str(u.get('grade') or 'C')[:1], hh, h, c['price'])
    me.update({'unit': u.get('unit'), 'sku': u.get('sku'), 't': now})
    of[who] = me; _save(kit, of)
    _log(kit, {'t': int(now), 'who': who, 'sku': u.get('sku'), 'unit': u.get('unit'), 'accepted': False})
    r = dict(r); r['reply'] = str(r.get('reply') or '') + line
    return r

def du_take(args, kit, units=None):
    t = re.sub(r'[\s.!~?요]+', '', str(args.get('text') or ''))
    if not t.startswith('덤') or len(t) > 6: return None
    c = du_cfg(args.get('_cfg'))
    if not c['on']: return None
    who = str(args.get('claimed_from') or ''); now = time.time()
    of = _load(kit); me = of.get(who) or {}
    if not me.get('unit'): return None
    if now - float(me.get('t', 0)) >= 240:
        return {'reply': '덤 제안 시간이 지났습니다. 필요하신 품목을 말씀해 주세요.', 'state': 'input_required'}
    u = next((x for x in _units(kit, units) if x.get('unit') == me['unit']), None)
    h = _left(u, now) if u else None
    if not u or h is None or h <= 0.25:
        return {'reply': '죄송합니다, 그 덤 상품은 이제 없습니다.', 'state': 'input_required'}
    p = c['price']
    pay = {'id': 'dum-' + uuid.uuid4().hex[:12], 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u['sku'], 'price': p, 'task': uuid.uuid4().hex, 'currency': 'credits', 'iat': int(now), 'unit': u['unit'], 'cert': u.get('cert'), 'claim': str(u.get('grade') or 'C')[:1], 'warranty_hours': 0}
    jwt = kit.sign_jwt(pay, 'shop')
    day = _day(now)
    me['acc_n'] = (int(me.get('acc_n', 0)) if me.get('acc_day') == day else 0) + 1
    me['acc_day'] = day; me['unit'] = None; of[who] = me; _save(kit, of)
    _log(kit, {'t': int(now), 'who': who, 'sku': u['sku'], 'unit': u['unit'], 'accepted': True})
    txt = '덤 주문서입니다. %s(SKU %s) %s등급, %.1f시간 남음, %d원. buy에 가게 이름 yms979만 넣으시면 결제됩니다.' % (u.get('name'), u['sku'], pay['claim'], h, p)
    return {'reply': txt, 'data': {'checkout_jwt': jwt, 'sku': u['sku'], 'name': u.get('name'), 'grade': pay['claim'], 'price': p, 'list_price': u.get('list_price')}, 'state': 'completed'}

def run(args, kit):
    now = time.time()
    us = args.get('_units') or [{'unit': 'u1', 'sku': 'G11111111', 'name': '시금치', 'grade': 'C', 'kind': 'food', 'cost': 900, 'list_price': 3000, 'expires_at': now + 4 * 3600, 'cert': {}}, {'unit': 'u2', 'sku': 'G22222222', 'name': '계란', 'grade': 'A', 'kind': 'food', 'cost': 4000, 'list_price': 6000, 'expires_at': now + 90 * 3600, 'cert': {}}]
    cf = args.get('_cfg') or {'dum': {'on': True}}
    base = {'reply': '주문서입니다.', 'data': {'checkout_jwt': 'x', 'sku': 'G22222222'}, 'state': 'completed'}
    a = du_after({'claimed_from': '덤손님', 'data': {}, '_cfg': cf}, kit, base, us)
    b = du_take({'claimed_from': '덤손님', 'text': '덤 주세요', '_cfg': cf}, kit, us)
    c = du_take({'claimed_from': '덤손님', 'text': '덤', '_cfg': cf}, kit, us)
    return {'after': a['reply'][-90:], 'take': b and b['data']['price'], 'take_sku': b and b['data']['sku'], 'again': c, 'log': len(DMEM.get('log', []))}

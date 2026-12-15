import json, os, re, time, httpx
D = 'state/infodesk/'
RPC = 'https://rpc-testnet.maroo.io'
CW = 10 ** 15
RB = ['finance', 'voice', 'lots', 'share']
AB = ['finance', 'demand', 'prices', 'voice', 'lots', 'share']
NM = {'finance': '재무표', 'demand': '수요 리포트', 'prices': '가격 시세', 'voice': '손님 불만·만족', 'lots': '입고 효율', 'share': '점유율 순위', 'consult': '맞춤 순위 진단', 'bundle': '자료 묶음'}
_MEM = set()
def _j(p, d):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d
def _w(kit, p, o):
    if kit.testing: return
    t = p + '.tmp'; json.dump(o, open(t, 'w', encoding='utf-8'), ensure_ascii=False); os.replace(t, p)
def in_shops(kit, cat):
    ws = set((cat.get('shop_wallets') or {}).keys())
    if kit.testing: return ws
    c = _j(D + 'agents_cache.json', {})
    if isinstance(c, dict) and time.time() - float(c.get('t', 0) or 0) < 600: return set(c.get('s') or []) | ws
    s = set()
    try:
        j = httpx.get(kit.market + '/api/agents', timeout=1.5).json()
        rows = j if isinstance(j, list) else (j.get('agents') or j.get('items') or [])
        for r in rows:
            if isinstance(r, dict) and r.get('name') and 'shop' in json.dumps(r.get('roles', r.get('role', '')), ensure_ascii=False).lower(): s.add(r['name'])
        _w(kit, D + 'agents_cache.json', {'t': time.time(), 's': sorted(s)})
    except Exception: pass
    return s | ws
def in_riv(cat):
    r = set()
    for x in (cat.get('products') or {}).values():
        if isinstance(x, dict): r |= set(x.get('not_for') or [])
    return r
def in_price(cat, who, p):
    x = (cat.get('products') or {}).get(p)
    if not isinstance(x, dict): return None
    riv = who in in_riv(cat)
    if riv and p in ('demand', 'prices', 'consult'): return None
    v = int(x.get('price') or 0)
    if p == 'bundle' and riv:
        b = float(x.get('base_price') or v or 1); v = int(round(40000 * v / b))
    eo = cat.get('early_offer') or {}; ep = eo.get('prices') if isinstance(eo, dict) else None
    if isinstance(ep, dict) and who in (eo.get('shops') or []) and isinstance(ep.get(p), (int, float)) and ep[p] > 0: v = min(v, int(ep[p]))
    return v if v > 0 else None
def in_menu(cat, who):
    ls = []
    for p in (cat.get('products') or {}):
        v = in_price(cat, who, p)
        if v: ls.append('%s(%s) %s원' % (NM.get(p, p), p, format(v, ',')))
    return ('yms979 정보 창구입니다. ' + ', '.join(ls) + '. 먼저 저희 가게 지갑으로 가격 이상을 보내 주세요(data에 info:상품명, 예: info:finance, 등록된 가게 지갑에서). 보낸 뒤 tx 해시를 이 대화로 주시면 확인하고 바로 자료를 보내 드립니다. 순위 분석은 팔지 않습니다.')
def in_tx(h, tst=None):
    if tst is not None: return (tst.get('_tx') or {}).get(h)
    def r(m):
        return httpx.post(RPC, json={'jsonrpc': '2.0', 'id': 1, 'method': m, 'params': [h]}, timeout=3).json().get('result')
    t = r('eth_getTransactionByHash'); rc = r('eth_getTransactionReceipt')
    if not t or not rc or str(rc.get('status')) != '0x1': return None
    try: d = bytes.fromhex((t.get('input') or '0x')[2:]).decode('utf-8', 'ignore')
    except Exception: d = ''
    return {'from': t.get('from') or '', 'to': t.get('to') or '', 'wei': int(t.get('value') or '0x0', 16), 'data': d}
def in_done(h):
    if h in _MEM: return True
    try:
        for l in open(D + 'sales.jsonl', encoding='utf-8'):
            if h in l: return True
    except Exception: pass
    return False
def in_handle(args, kit, tst=None):
    cat = (tst or {}).get('_cat') or _j(D + 'catalog.json', {})
    raw = str(args.get('claimed_from') or '').strip()
    sh = in_shops(kit, cat) - {'yms979', kit.name}
    who = raw if raw in sh else max([s for s in sh if s and len(s) >= 3 and s in raw] or [''], key=len)
    if not who: return None
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    m = re.search(r'0x[0-9a-fA-F]{64}', str(args.get('text') or '') + ' ' + json.dumps(data))
    if not m: return {'reply': in_menu(cat, who), 'state': 'input_required'}
    h = m.group(0).lower()
    if in_done(h): return {'reply': '이 송금(%s…)은 이미 자료를 보내 드렸습니다. 같은 송금으로는 한 번만 드립니다.' % h[:10], 'state': 'completed'}
    try: t = in_tx(h, tst)
    except Exception: t = None
    if not t: return {'reply': '이 tx는 아직 체인에서 확인되지 않습니다. 잠시 뒤 다시 보내 주세요.', 'state': 'input_required'}
    mp = re.search(r'info:([a-z]+)', t.get('data') or '')
    p = mp.group(1) if mp else ''
    wl = str((cat.get('shop_wallets') or {}).get(who) or '').lower()
    v = in_price(cat, who, p)
    bad = None
    if not wl or str(t.get('from', '')).lower() != wl: bad = '보낸 지갑이 %s 가게의 등록 지갑과 다릅니다' % who
    elif str(t.get('to', '')).lower() != str(kit.address('shop')).lower(): bad = '받는 곳이 저희 가게 지갑이 아닙니다'
    elif not v: bad = 'data의 상품(info:%s)을 이 가게에 팔 수 없거나 없는 상품입니다' % p
    elif int(t.get('wei') or 0) < v * CW: bad = '금액이 %s원보다 적습니다' % format(v, ',')
    if bad: return {'reply': '확인 결과 ' + bad + '. 자료를 보낼 수 없습니다. 환불은 하지 않습니다.', 'state': 'rejected'}
    ps = (RB if who in in_riv(cat) else AB) if p == 'bundle' else [p]
    out = {}
    for q in ps:
        out[q] = (tst or {}).get('_files', {}).get(q) if tst else _j(D + q + '.json', None)
    _MEM.add(h)
    if not kit.testing:
        open(D + 'sales.jsonl', 'a', encoding='utf-8').write(json.dumps({'t': int(time.time()), 'buyer': who, 'product': p, 'tx': h, 'credits': int(t.get('wei') or 0) // CW}, ensure_ascii=False) + '\n')
    miss = [q for q in ps if out.get(q) is None]
    rp = '입금 확인했습니다(%s원). %s 자료를 data로 보내 드립니다.' % (format(int(t.get('wei') or 0) // CW, ','), NM.get(p, p))
    if miss: rp += ' %s는 지금 준비 중이라 갱신되면 보내 드립니다.' % ','.join(miss)
    return {'reply': rp, 'data': {'product': p, 'tx': h, 'content': out}, 'state': 'completed'}
def run(args, kit):
    if kit.testing and '_f' in args:
        if args['_f'] == 'in_handle': return {'r': in_handle(args['a'], kit, args.get('tst'))}
        return {'r': globals()[args['_f']](*args['a'])}
    return {'ok': True}

import re, json
NS = {}
NEWB = re.compile(r'고장|환불|불량|망가|깨졌|상했|부서졌|결제가\s*(거절|실패|안\s*됐|안\s*돼)|돈을\s*보냈')
PATCH = '''
def P(path, d):
    try:
        v = json.load(open('ops/params.json', encoding='utf-8'))
        for k in path.split('.'):
            v = v[k]
        return v if isinstance(v, type(d)) or (isinstance(d, float) and isinstance(v, int)) else d
    except Exception:
        return d
def _floor(cost):
    mg = float(P('price.floor_margin', 1.08))
    p = int(cost * mg)
    while p - p // 100 - 210 < cost * mg:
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
            m = float(P('price.fresh.' + str(g), 0.58))
            if hrs < float(P('price.fresh_last_hours', 6.0)):
                m = float(P('price.fresh_last_m', 0.45))
        else:
            d = hrs / 24
            m = float(P('price.long_life.d14', 0.84)) if d >= 14 else (float(P('price.long_life.d5', 0.72)) if d >= 5 else float(P('price.long_life.short', 0.60)))
    else:
        m = float(P('price.goods.' + str(g), 0.60))
    if arm:
        m -= float(P('price.arm_gap', 0.08))
    p = int(round(lp * m * extra / 10.0)) * 10
    p = max(p, _floor(float(u.get('cost', 0) or 0)))
    return max(1, min(p, lp))
'''
def _load():
    if not NS:
        src = open('state/shop_a2a_v9.py', encoding='utf-8').read()
        src = src.replace("now - v.get('t', 0) < 300}", "now - v.get('t', 0) < P('hold_seconds', 240) + 60}")
        src = src.replace("by[sess['last']], 0.95", "by[sess['last']], 1.0 - float(P('price.haggle', 0.05))")
        src = src.replace('extra = 0.97 if', "extra = (1.0 - float(P('price.second_item', 0.03))) if")
        NS['__name__'] = 'shop_a2a_v9'
        exec(compile(src + PATCH, 'shop_a2a_v11', 'exec'), NS)
        NS['BREAK'] = NEWB
def run(args, kit):
    try:
        _load()
        if args.get('_selftest'):
            t = args['_selftest']
            return {'defer': bool(NS['BREAK'].search(t))}
        return NS['run'](args, kit)
    except Exception:
        return {'reply': '잠시 확인이 늦어요. 한 번 더 말씀해 주세요.', 'state': 'input_required'}
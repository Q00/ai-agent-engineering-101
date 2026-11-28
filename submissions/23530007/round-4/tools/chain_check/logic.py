import json, time
DEF = ['쌀이랑 계란, 김치 필요해요', '생수, 라면, 사과 있나요?', '감자 및 양파 주세요', '콩나물/시금치/망고', 'SKU G0011e806 이랑 G36ca7485 주세요', '안녕하세요, 쌀이랑 계란이랑 두부, 그리고 망고 있어요?', '고등어랑 가자미 각각 하나씩이요. 서명된 결제 영수증도 부탁드려요', '장보기 목록:\n- 우유\n- 계란\n- 사과']

class K:
    def __init__(s, k):
        s._k = k
        s.testing = True
    def __getattr__(s, a):
        return getattr(s._k, a)


def _diag(t, who, k):
    d = {}
    try:
        rd = json.load(open('state/reply_dict.json', encoding='utf-8'))
        d['c_fit'] = (rd.get('c_fit') or {}).get(who)
        d['c_buyer'] = who in (rd.get('c_buyers') or [])
        sh = rd.get('c_shelf_h') or {}
        ns = {}
        exec(open('state/a2a_new_v11.py', encoding='utf-8').read(), ns)
        exec(open('tools/a2a_state/logic.py', encoding='utf-8').read(), ns)
        exec(open('tools/a2a_price/logic.py', encoding='utf-8').read(), ns)
        inv = ns['st_inventory'](k)
        raw = list(inv.get('units', [])) + list(inv.get('stale_c', []) or [])
        now = time.time(); cs = []
        for u in raw:
            if str(u.get('grade')).upper() != 'C' or not ns['_hit'](u, t): continue
            e = ns['_t'](u.get('expires_at')); s = sh.get(u.get('sku'))
            cs.append([u.get('sku'), round((e - now) / 3600.0, 1) if e else None, round((e - now) / 3600.0 / s, 2) if e and s else None])
        d['c_units'] = len(cs); d['c_sample'] = cs[:4]
        d['nC_inv'] = sum(1 for u in raw if str(u.get('grade')).upper() == 'C')
        try:
            P = json.load(open('ops/params.json', encoding='utf-8'))
        except Exception:
            P = {}
        u0 = [u for u in raw if str(u.get('grade')).upper() == 'C' and ns['_hit'](u, t)]
        if u0:
            try:
                d['price'] = ns['pr_quote'](u0[0], {}, 0, P, now).get('price')
            except Exception as e:
                d['price_err'] = repr(e)[:150]
    except Exception as e:
        d['err'] = repr(e)[:200]
    return d


def run(args, kit):
    texts = args.get('texts') or DEF
    layers = args.get('layers') or ['a2a_new', 'a2a_one', 'shop_a2a']
    n = int(args.get('n') or 110); tl = int(args.get('tail') or 0)
    k = K(kit)
    out = []
    for i, t in enumerate(texts):
        who = args.get('who') or ('시뮬손님%d' % i)
        row = {'t': t[:30]}
        if args.get('diag'):
            row['diag'] = _diag(t, who, k)
        for L in layers:
            try:
                ns = {}
                exec(open('tools/%s/logic.py' % L, encoding='utf-8').read(), ns)
                r = ns['run']({'text': t, 'data': {}, 'claimed_from': who, 'task_id': 'x', 'context_id': 'c%d' % i, 'history': []}, k)
                d = r.get('data') if isinstance(r.get('data'), dict) else {}
                cs = [c for c in (d.get('checkouts') or []) if c]
                rp = str(r.get('reply', ''))
                row[L] = {'n': len(cs), 'sku': [str(c.get('sku', ''))[-4:] for c in cs if isinstance(c, dict)], 'r': rp[:n], 'st': r.get('state')}
                if tl: row[L]['tail'] = rp[-tl:]
            except Exception as e:
                row[L] = {'err': repr(e)[:120]}
        out.append(row)
    return {'rows': out}

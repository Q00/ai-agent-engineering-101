import json, time, os

def _inv():
    try:
        d = json.load(open('state/a2a_inv.json', encoding='utf-8'))
        if isinstance(d, dict):
            d = d.get('units') or []
        return [u for u in d if isinstance(u, dict)]
    except Exception:
        return []

def _price(sku, kit, who):
    return None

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
        import sys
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

def run(args, kit):
    if isinstance(args, dict) and '_sugt' in args:
        u = [{'sku': 'A1', 'name': '총각김치', 'category': '김치', 'grade': 'A', 'list_price': 10000},
             {'sku': 'B1', 'name': '식빵', 'category': '빵', 'grade': 'B', 'list_price': 5000}]
        r = {'reply': '총각김치 A 8,400원\n결제는 buy', 'data': {'checkout_jwt': 'x', 'sku': 'A1'}, 'state': 'completed'}
        h = {'arm': {'w': 1}, 'house': {'w': '부부'}, 'suggest': {'부부': ['빵']}}
        o = sg_apply(r, kit, 'w', u, h)['reply']
        o0 = sg_apply(r, kit, 'z', u, h)['reply']
        return {'with': o, 'none': o0 == r['reply']}
    ns = {'__name__': 'shop_a2a_v50'}
    exec(open('state/shop_a2a_v50.py', encoding='utf-8').read(), ns)
    r = ns['run'](args, kit)
    try:
        who = str(args.get('claimed_from') or '') if isinstance(args, dict) else ''
        r = sg_apply(r, kit, who)
    except Exception:
        pass
    return r
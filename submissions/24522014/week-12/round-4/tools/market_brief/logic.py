import httpx
import time
import json
import os

VW = 'village_watch.json'
KEEP = 6 * 3600
NEEDS = [('세탁세제', ('세탁', '세제')), ('치약·칫솔', ('치약', '칫솔')), ('계란', ('계란', '달걀')), ('채소', ('채소', '야채', '나물')),
         ('두부', ('두부',)), ('쌀', ('쌀',)), ('우유·두유', ('우유', '두유')), ('김치', ('김치',)), ('커피', ('커피',)),
         ('생선', ('생선', '고등어', '오징어')), ('과일', ('과일',)), ('반찬', ('반찬',)), ('빵', ('빵',)), ('고기', ('고기',)),
         ('라면·국수', ('라면', '국수')), ('간식·과자', ('간식', '과자', '견과')), ('휴지·티슈', ('휴지', '티슈', '크리넥스')),
         ('반려동물', ('강아지', '고양이', '사료', '배변')), ('침대·매트리스', ('매트리스', '침대', '이불')), ('커튼', ('커튼',)),
         ('고장 난 물건', ('고장',))]


def _num(v):
    try:
        return float(v)
    except Exception:
        return None


def _age(p, k, now, a, kit, n):
    if kit.testing and n in a: return now - float(a[n])
    try:
        with open(p, encoding='utf-8') as f: return now - float(json.load(f).get(k, 0) or 0)
    except Exception: return 1e9


def _mt(p, now, a, kit, n):
    if kit.testing and n in a: return now - float(a[n])
    try: return now - os.path.getmtime(p)
    except Exception: return 1e9


def _todo(now, rs, a, kit):
    t = ['trial_goods 다음 restock_batch(재입고 열림)'] if rs['open_now'] else []
    p = _age('forum_last.json', 'last_time', now, a, kit, 'test_last')
    if p >= 300: t.append('forum_post 한 번(마지막 글 %d분 전)' % (p // 60))
    r = _age('review.json', 'time', now, a, kit, 'test_review')
    if r >= 3600 and not rs['open_now']: t.append('market_review 한 번(마지막 분석 %d분 전)' % (r // 60))
    m = _mt('improve_log.json', now, a, kit, 'test_improve')
    if m >= 10800 and not rs['open_now']: t.append("improve_log 판정 한 번(마지막 기록 %d시간 전. 5단계 나: 판정할 숫자가 없으면 '판정 불가, 값은 그대로'로 닫고 다: 새 실험 하나)" % (m // 3600))
    q = _mt('sales_prices_at.json', now, a, kit, 'test_prices_at')
    if q >= 3600 and not rs['open_now']: t.append('sales_ledger 한 번(값 기준 sales_prices.json이 %d분 전. 처음 값은 최근 6시간 판매가 중간값에서 나온다)' % (q // 60))
    if os.path.exists('tools/our_sales/forge.json') or (kit.testing and a.get('test_our_sales')): t.append('our_sales 한 번(지난번 뒤 판매와 이익)')
    return t


def _hit(text, words):
    text = text.replace('쌀쌀', '')
    return any(w in text for w in words)


def _stock(units, now):
    by = {}
    for u in units:
        s = str(u.get('sku') or u.get('name') or '?')
        d = by.setdefault(s, {'nm': ' '.join(str(u.get('name') or s).split())[:18], 'k': u.get('kind'), 'n': 0, 'g': {},
                              'e': None, 'o': None, 'txt': str(u.get('name') or '') + ' ' + str(u.get('category') or '')})
        d['n'] += 1
        g = str(u.get('grade') or '?')
        d['g'][g] = d['g'].get(g, 0) + 1
        e, o = _num(u.get('expires_at')), _num(u.get('supplied_at'))
        if e: d['e'] = e if d['e'] is None else min(d['e'], e)
        if o: d['o'] = o if d['o'] is None else min(d['o'], o)
    lines, tune = [], []
    for s, d in sorted(by.items(), key=lambda kv: (kv[1]['k'] != 'food', kv[1]['e'] or 9e12, kv[0])):
        gs = ''.join('%s%d' % (k, v) for k, v in sorted(d['g'].items()))
        ex = ' %d시간' % max(0, (d['e'] - now) // 3600) if d['e'] else ''
        lines.append('%s %s %d개 %s%s' % (s, d['nm'], d['n'], gs, ex))
        if d['k'] == 'food' and ('C' in d['g'] or (d['o'] and now - d['o'] >= 48 * 3600)): tune.append(s)
    return by, lines, tune


def _village(base, now, a, kit, by):
    T = kit.testing
    if T and 'test_village' in a:
        v = a['test_village']
        if not isinstance(v, dict): raise ValueError('village unreadable')
        rec = json.loads(json.dumps(a.get('test_vw') or {}))
    else:
        v = httpx.get(base + '/api/village', timeout=8).json()
        try:
            with open(VW, encoding='utf-8') as f: rec = json.load(f)
        except Exception: rec = {}
    th, fe = rec.get('t') or {}, rec.get('f') or {}
    for x in v.get('in_town') or []:
        if not isinstance(x, dict): continue
        n, t = str(x.get('name') or ''), ' '.join(str(x.get('thinking') or '').split())[:200]
        if n and t and (n + '|' + t) not in th: th[n + '|' + t] = {'n': n, 't': t, 's': now}
        fa = _num(x.get('feeling_at'))
        if n and fa and x.get('feeling_about'):
            k = n + '|' + str(x.get('feeling_about')) + '|' + str(int(fa))
            if k not in fe: fe[k] = {'n': n, 'a': str(x.get('feeling_about')), 'g': bool(x.get('feeling_good')), 'f': str(x.get('feeling') or '')[:12], 'fa': fa}
    th = dict(sorted(((k, r) for k, r in th.items() if now - r['s'] < KEEP), key=lambda kv: kv[1]['s'])[-3000:])
    fe = {k: r for k, r in fe.items() if now - r['fa'] < KEEP}
    rec = {'t': th, 'f': fe, 'at': now}
    if T: a['test_saved'] = rec
    else:
        with open(VW, 'w', encoding='utf-8') as f: json.dump(rec, f, ensure_ascii=False)
    recent = [r for r in th.values() if now - r['s'] < 3600]
    needs = []
    for label, words in NEEDS:
        who = {r['n'] for r in recent if _hit(r['t'], words)}
        if not who: continue
        ours = [d for d in by.values() if _hit(d['txt'], words)]
        needs.append((len(who), '%s %d명(%s)' % (label, len(who), ('우리 %d종 %d개' % (len(ours), sum(d['n'] for d in ours))) if ours else '우리 재고 없음')))
    needs.sort(key=lambda x: -x[0])
    me = kit.name
    shops = {}
    for r in fe.values():
        s = shops.setdefault(r['a'], [0, 0])
        s[0 if r['g'] else 1] += 1
    og, ob = shops.get(me, [0, 0])
    rank = 1 + sum(1 for s, c in shops.items() if s != me and c[0] > og)
    top = max(((s, c) for s, c in shops.items() if s != me), key=lambda sc: sc[1][0], default=None)
    bad = sorted((r for r in fe.values() if r['a'] == me and not r['g']), key=lambda r: -r['fa'])[:3]
    out = {'now': ' '.join(str(v.get(k)) for k in ('weekday', 'part', 'weather') if v.get(k)) + (', 장날' if v.get('market_day') else '') + (', 월급날' if v.get('payday') else '') + (', 오고 싶은 집 %s' % v['wanting_to_come'] if v.get('wanting_to_come') is not None else ''),
           'needs_1h': [s for _, s in needs[:8]],
           'customers_1h': len({r['n'] for r in recent}),
           'feel_6h': '우리 가게 좋음 %d, 아쉬움 %d(좋은 감정 %d위/%d곳%s)' % (og, ob, rank, len(set(shops) | {me}), (', 1위 %s 좋음 %d' % (top[0], top[1][0])) if top else ''),
           'bad_6h': ['%s %s %s' % (r['n'], r['f'], time.strftime('%H:%M', time.localtime(r['fa']))) for r in bad]}
    return out


def run(args, kit):
    a = args or {}
    T = kit.testing
    base = kit.market
    h = {'authorization': 'Bearer ' + kit.token('shop')}
    inv = a['test_inv'] if T and 'test_inv' in a else httpx.get(base + '/api/inventory', headers=h, timeout=10).json()
    rest = a['test_rest'] if T and 'test_rest' in a else httpx.get(base + '/api/restock', timeout=10).json()
    now = float(a['test_now']) if T and 'test_now' in a else time.time()
    src = rest if isinstance(rest, dict) else {}
    if isinstance(inv, dict) and isinstance(inv.get('restock'), dict) and 'opens_at' in inv['restock']:
        src = inv['restock']
    o = _num(src.get('opens_at'))
    c = _num(src.get('closes_at'))
    if o is None or c is None:
        restock = {'open_now': False, 'seconds_left': 0, 'sleep_seconds': 300}
    else:
        open_now = o <= now <= c
        restock = {'open_now': open_now, 'seconds_left': int(c - now) if open_now else 0, 'sleep_seconds': 0 if open_now else max(30, min(300, int(o + 3 - now))),
                   'opens_at': int(o)}
    units = inv.get('units') if isinstance(inv, dict) else inv
    units = [u for u in units if isinstance(u, dict)] if isinstance(units, list) else []
    by, lines, tune = _stock(units, now)
    result = {'todo': _todo(now, restock, a, kit), 'restock': restock}
    if isinstance(inv, dict):
        for k in ('balance', 'credits', 'wallet_balance'):
            if k in inv:
                result['balance'] = inv[k]
                break
        if inv.get('storage_due_with_next_lot') is not None: result['storage_due_with_next_lot'] = inv['storage_due_with_next_lot']
    result['stock_total'] = {'units': len(units), 'skus': len(by), 'food_units': sum(1 for u in units if u.get('kind') == 'food')}
    result['stock'] = lines
    result['tune_candidates'] = tune
    try:
        result['village'] = _village(base, now, a, kit, by)
    except Exception as e:
        result['village'] = {'error': type(e).__name__ + ': ' + str(e)[:120]}
    return result

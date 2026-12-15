def _public_result(tool, data):
    """Summarize the native result while keeping failures and options visible."""
    data = data if isinstance(data, dict) else {}
    status = data.get("status")
    failure = data.get("error")
    if isinstance(status, int) and status >= 400:
        failure = f"HTTP {status}"
    refused = data.get("refused")
    if refused:
        failure = failure or refused
    facts = []
    options = "look, sleep"
    if tool == "restock":
        logs = data.get("log", [])
        paid = sum(row.get("paid", 0) for row in logs)
        bought = sum(row.get("bought", 0) for row in logs
                     if isinstance(row.get("code"), int) and 200 <= row["code"] < 300)
        problems = [str(row.get("skip") or row.get("code") or "market confirmation missing")
                    for row in logs if row.get("skip") or (row.get("paid") and
                        (not isinstance(row.get("code"), int) or not 200 <= row["code"] < 300))]
        if data.get("open") is False:
            failure = "공급 창 닫힘"
        elif problems:
            failure = " / ".join(dict.fromkeys(problems[:3]))
        facts.append(f"매입 확정 {bought}개, 결제 {paid:,}크레딧")
        if data.get("opens_at"):
            facts.append(f"다음 개장 {data['opens_at']} (Unix 초)")
        options = "inventory_sync, look, sleep" if bought else options
    elif tool == "plan":
        facts.append(f"공급 {'열림' if data.get('supply_open') else '닫힘/미확인'}, 개장 {data.get('opens_at')} (Unix 초)")
        facts.append("확인 항목 " + ", ".join(data.get("due") or []))
    elif tool == "memo":
        facts.append(f"판단 기록 {data.get('id') or '변화 없음'}, sleep {data.get('sleep', '?')}초 후보")
    elif tool in ("book_check", "score", "inventory_sync"):
        if data.get("cash") is not None:
            facts.append(f"현금 {data['cash']:,}크레딧")
        if data.get("balance") is not None:
            facts.append(f"잔고 {data['balance']:,}크레딧")
        if data.get("rank") is not None:
            facts.append(f"순위 {data['rank']}위")
        if data.get("units") is not None:
            facts.append(f"재고 {data['units']}개")
        if "bought_units" in data:
            facts.append(f"매입 {data['bought_units']}개, 판매 {data['sold_units']}개, 만료 {data['expired_units']}개")
    elif tool == "price_rule":
        facts.append(f"가격표 갱신 {data.get('units', len(data))}개")
    elif tool in ("forum_post", "forum_watch"):
        if data.get("post"):
            facts.append(f"게시 1건, ID {data['post']}")
        if data.get("skipped"):
            failure = failure or data["skipped"]
        if data.get("new"):
            for item in data["new"][:2]:
                if isinstance(item, dict):
                    facts.append(f"새 글 {item.get('id')}번 {str(item.get('text', ''))[:120]}")
        if data.get("errors"):
            failure = failure or data["errors"]
    elif tool == "card_writer":
        facts.append(f"카드 {'1건 갱신' if data.get('card') else '변화 없음'}")
    elif tool in ("market_trend", "customer_book", "demand_map", "regular_model", "policy"):
        for key, title in (("sku_count", "시세 품목"), ("buyers", "손님"), ("asks", "문의 품목"),
                           ("view", "정책 행"), ("changes", "변경")):
            value = data.get(key)
            if isinstance(value, (list, dict)):
                value = len(value)
            if isinstance(value, int):
                facts.append(f"{title} {value}건")
    if not facts:
        facts.append("확인된 변화 0건")
    detail = {
        "book_check": "data/book.jsonl", "card_writer": "card.json",
        "customer_book": "data/customer_book.json", "demand_map": "data/asks.json",
        "forum_post": "data/forum.json", "forum_watch": "data/forum_mentions.json",
        "inventory_sync": "data/stock.json", "market_trend": "data/trend.json",
        "memo": "data/lessons.json", "plan": "data/plan.json", "policy": "data/policy_view.json",
        "price_rule": "data/prices.json", "regular_model": "data/regular_demand.json",
        "restock": "data/restock.json", "score": "data/score.json",
    }[tool]
    first = f"FAIL: {' '.join(str(failure).split())[:180]}" if failure else "OK"
    return f"{first}\n{' / '.join(facts)[:490]}\n상세 {detail}\n선택: {options}"


def run(args, kit):
    data = _native_run(args, kit)
    return _public_result('restock', data)


run.native = lambda args, kit: _native_run(args, kit)

import os
from pathlib import Path
import fcntl, hashlib, json, time, collections, httpx
from decimal import Decimal, ROUND_CEILING
from pathlib import Path
from runpy import run_path
BASE = 'G08f8a849 G0467ce40 G2b27288a G00b8acf0 G0746760c Ge7c7a1f6 Gab7c8b3d G159be1f8 G02f9f99c G6e208aec G5e1cf31d G3c4127d8'.split()
C = collections.Counter
AB_FLOOR = {BASE[0], BASE[6], BASE[-1]}
SPINACH = 'G35745411'
FOOD = AB_FLOOR | {SPINACH}
MISS_MARGIN_PAUSE_S = 6 * 3600
MAX_NEIGHBOR_WINDOW_GAP_S = 25 * 60  # The 20-minute market slots have up to 5 minutes of jitter.
GOODS_C_MAX_COST = 20000

def read_policy():
    lock = os.open('data', os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(lock, fcntl.LOCK_SH)
        with open('data/policy.json') as policy:
            return json.load(policy)
    finally:
        os.close(lock)

def recent_book(path, cutoff):
    with open(path, 'rb') as stream:
        pos, tail = stream.seek(0, 2), b''
        while pos:
            start = max(0, pos - 65536)
            stream.seek(start)
            lines = (stream.read(pos - start) + tail).split(b'\n')
            tail = lines.pop(0) if start else b''
            for line in reversed(lines):
                try: row = json.loads(line)
                except ValueError: continue
                if row.get('ts', 0) < cutoff: return
                yield row
            pos = start
def um(us, P, values):
    stat = values['purchase_price_stat']; g = lambda k: P.get(k, {}).get(stat, 0); m = 0
    for u in us: c = float(u.get('cost') or 0); q = g(u.get('grade')) or g('B') * values['margin_grade_b_factor'] or g('A') * values['margin_grade_a_factor']; m += q * .99 - 210 - c if q else -c * .3
    return m / max(1, len(us))
def rice_prices(prices, values, fallback):
    result = {grade: dict(q, rice_target=q.get(fallback, 0)) for grade, q in prices.items()}
    adjusted = {}
    for grade, factor in (('A', .99), ('B', 1.10), ('C', 1)):
        q = result.get(grade, {})
        if q.get('n', 0) >= values['price_min_samples'] and q.get('median'):
            adjusted[grade] = q['rice_target'] = q['median'] * factor
    c = result.get('C', {})
    b = prices.get('B', {}).get(values['price_stat'], 0)
    a = prices.get('A', {}).get(values['price_stat'], 0)
    ceiling = adjusted.get('B', 0) * .95 or adjusted.get('A', 0) * .85 or b * .95 or a * .85
    if c.get('rice_target') and ceiling:
        c['rice_target'] = min(c['rice_target'], ceiling)
    return result

def market_grade_prices(table, values):
    """Keep an exact observed grade and disclose each fallback source and factor."""
    valid = {grade: row for grade, row in table.items()
             if grade in ("A", "B", "C") and isinstance(row.get("median"), (int, float))
             and row["median"] > 0}
    factors = {"A": values["margin_grade_a_factor"], "B": values["margin_grade_b_factor"], "C": 1}
    result = {}
    for grade in ("A", "B", "C"):
        source = grade if grade in valid else next((key for key in ("B", "A", "C") if key in valid), None)
        if source is None:
            continue
        data = valid[source]
        factor = 1 if source == grade else factors[source]
        result[grade] = dict(data, median=data["median"] * factor, p25=(data.get("p25") or data["median"]) * factor,
                             source=source, factor=factor)
    return result


def rejection(sku, reason, units, prices, margin, values):
    stat = values['purchase_price_stat']
    details = []
    for unit in units:
        grade, cost = unit.get('grade'), unit.get('cost')
        c = float(cost or 0)
        evidence = prices.get(grade, {})
        if values.get("public_comparison"):
            source, factor = evidence.get("source"), evidence.get("factor", 1)
            price = evidence.get(stat, 0)
        elif reason == 'food quote':
            source, factor = grade, values['food_quote_factor']
            price = prices.get(source, {}).get(stat, 0) * factor
        else:
            for source, factor in ((grade, 1), ('B', values['margin_grade_b_factor']), ('A', values['margin_grade_a_factor'])):
                price = prices.get(source, {}).get(stat, 0) * factor
                if price: break
        n = evidence.get("n", 0) if values.get("public_comparison") else prices.get(source, {}).get('n', 0)
        label = f'{source}:{stat}*{factor:g}' if price else None
        if label and values.get("public_comparison"):
            label += f"·{evidence.get('hours')}h"
        net = price * .99 - 210 - c if price or reason == 'food quote' else -c * .3
        details.append([grade, cost, label, round(price, 4), n if price else 0,
                        round(c * values['food_floor_multiple'] + values['food_floor_add'], 4) if cost else None, round(net, 4)])
    return [sku, reason, round(margin, 4), details]
def save_rejection(evidence, sku, checks, market, inventory, read_data, ts, closes):
    try:
        listed = read_data('prices')
    except (OSError, ValueError):
        listed = {}
    if not isinstance(listed, dict):
        listed = {}
    units = []
    for grade, cost, basis, comparison, n, floor, net in evidence[3]:
        own = sorted({price for row in inventory.get('units', [])
                      if row.get('sku') == sku and row.get('grade') == grade
                      if isinstance(price := listed.get(row.get('unit'), {}).get('price'), (int, float))})
        market_grade = market.get(grade, {})
        units.append(dict(grade=grade, cost=cost, food_floor=floor, market_median=market_grade.get('median'),
                          market_n=market_grade.get('n'), posted=own, comparison=comparison, basis=basis,
                          comparison_n=n, unit_margin=net))
    log = Path('data/standing_buy/quote_rejections.jsonl')
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(dict(ts=ts, window_end=closes, sku=sku, rejected_by=checks,
                                         units=units), ensure_ascii=False) + "\n")
    except OSError:
        pass

def _native_run(a, kit):
    f = a.get('fixture', {}); ah = {'authorization': 'Bearer ' + kit.token('shop')}; now = time.time(); t0 = f.get('t0', now); waited = 0
    G = lambda k, d: f[k] if k in f else d(k)
    api = kit.market + '/api/'
    N = lambda k: httpx.get(api + k, headers=ah, timeout=20).json()
    J = lambda k: json.load(open('data/' + k + '.json'))
    S = lambda j: httpx.post(api + 'supply', json=j, headers=ah, timeout=15)
    selection = a.get('selected')
    if not selection and not a.get('dry'):
        return {"plan": [], "log": [], "error": "buy에 매입 품목과 수량을 지정하세요."}
    rr = G('restock', N)
    preview = a.get('preview') is True
    if selection and (not rr.get('open') or not rr.get('opens_at')
                      or now >= float(rr.get('closes_at') or rr['opens_at'] + 180)
                      or a.get('window_open') is not None and rr['opens_at'] != a['window_open']):
        return dict(rr, open=False, plan=[])
    if selection and not preview and a.get("window_open") is None:
        effective_end = float(rr.get("closes_at") or rr["opens_at"] + 180)
        if effective_end - now < 15:
            return dict(rr, open=False, plan=[], deferral="supply window time remaining", remaining_s=effective_end-now)
    if not rr.get('open'):
        waited = max(0, float(rr.get('opens_at', now)) - time.time()) + 3
        if waited > 28: return dict(rr, waited=0, plan=[])
        time.sleep(waited); rr = G('after', lambda k: N('restock')); now = time.time()
    dry_values = f.get('thresholds') if a.get('dry') else None
    policy = read_policy() if dry_values is None or 'policy' not in f else {}
    values = policy['thresholds'] if dry_values is None else dry_values
    if selection:
        values = dict(values, food_floor_multiple=1.03, food_floor_add=300, goods_c_max_cost=GOODS_C_MAX_COST)
    goods_c_max_cost = values.get('goods_c_max_cost', GOODS_C_MAX_COST)
    if type(goods_c_max_cost) is not int or not 1 <= goods_c_max_cost <= GOODS_C_MAX_COST:
        goods_c_max_cost = GOODS_C_MAX_COST
    cl = float(rr.get('closes_at') or 9e12)
    quote_deadline = min(float('inf') if selection else t0 + 55, cl - 15, a.get('deadline') or float('inf'))
    over = lambda w=0: time.time() + w > quote_deadline
    inv = G('inventory', N)
    trend = G('trend', J) if not selection or f else {}
    regs = G('regulars', J) if not selection else {}
    demand = G('asks', J) if not selection else {}
    ac = C(demand.get('asks', {}))
    E = {}
    try: PO = f.get('policy', policy); PC = {k: max(1, min(12, int(v))) for k, v in {**PO.get('restock_cap', {}), '': PO.get('default_cap')}.items() if v}
    except Exception: PC = PO = {}
    PC[BASE[0]] = 8  # Effective rice cap for the owner-approved experiment.
    rice_c_cap = (PO.get('food_c_cap') or {}).get(BASE[0], 0)
    rice_c_cap = 6 if selection else min(max(0, rice_c_cap), 6) if type(rice_c_cap) is int else 0
    REG = [s for s, c in C(s for b in regs.get('buyers', {}).values() if b.get('our_n') and b.get('last_ts', 0) >= now - 86400 and (b.get('next_expected_ts') or 1e12) <= now + 21600 for s in b.get('skus', {}) if s not in BASE).most_common(3) if c >= 2]
    miss = demand.get('miss', {}) if 0 <= now - demand.get('ts', 0) <= 3600 else {}
    hist = f.get('hist', []); so = f.get('sold', [])
    sold_grades = C(f.get('sold_grades_24h', ()))
    handled = {u['sku'] for u in hist} | {s for _, s in so}
    for j in () if 'hist' in f else recent_book('data/book.jsonl', 0 if miss else now - 172800):
        try:
            if miss:
                handled.update(u['sku'] for key in ('bought', 'sold', 'expired')
                               for u in j.get(key) or [] if isinstance(u, dict) and 'sku' in u)
            if j.get('ts', 0) >= now - 172800:
                hist += j.get('bought') or []; so += [(j['ts'], u['sku']) for u in j.get('sold') or []]
                if j.get('ts', 0) >= now - 86400:
                    sold_grades.update((u['sku'], u.get('grade')) for u in j.get('sold') or [])
        except (KeyError, TypeError): pass
    R = C(s for t, s in so if t >= now - 43200); R2 = C(s for t, s in so if t >= now - 172800)
    try: rv = G('reserved', J)
    except FileNotFoundError: rv = {}
    pr = trend.get('prices', {}); cnt = trend.get('counts', {})
    public = None
    public_c_sold = set()
    complete_comparisons = False
    if selection:
        try:
            snapshot = G('market_comparisons', J)
            snapshot_age = now - snapshot.get("as_of", 0)
            if 0 <= snapshot_age < 72 * 3600:
                public = {sku: market_grade_prices(rows, values)
                          for sku, rows in snapshot.get("prices", {}).items()
                          if any(row.get("median") for row in rows.values())}
                public_c_sold = {
                    sku for sku, rows in snapshot.get("prices", {}).items()
                    if type(last_sale := rows.get("C", {}).get("last_public_sale_at")) in (int, float)
                    and 0 <= now - last_sale <= 72 * 3600
                }
                pr = public
                complete_comparisons = snapshot.get("coverage_72h") is True and snapshot_age <= 900
        except (OSError, ValueError, TypeError):
            pass
    gc, have, ab, old = C(), C(), C(), C()
    for u in inv.get('units', []):
        s, g = u.get('sku'), u.get('grade')
        gc[s, g] += 1; have[s] += 1
        if float(u.get('supplied_at') or now) <= now - 43200: old[s, g] += 1
        if g in ('A', 'B') and (s not in AB_FLOOR or rv.get(u.get('unit'), {}).get('until', 0) <= now): ab[s] += 1
    hist = [u for u in hist if u.get('supplied_at', now) >= now - 172800]
    def recent_sales(sku):
        return sum(t >= now - 10800 for t in cnt.get(sku, []))

    for s in (() if selection else {u['sku'] for u in hist}):
        us = [u for u in hist if u['sku'] == s]; n3 = recent_sales(s); rate = .05 * n3; P = pr.get(s, {})
        ex = [float(u['expires_at']) - float(u.get('supplied_at') or now) for u in us if u.get('expires_at')]
        H = sum(ex) / 3600 / len(us) if ex else 48
        pen = sum(u.get('cost', 0) for u in us) / len(us) * max(0, 1 - H * rate) if ex else 0
        plan_values = values
        if s == BASE[0]:
            P = rice_prices(P, values, values['purchase_price_stat'])
            plan_values = dict(values, purchase_price_stat='rice_target')
        em = um(us, P, plan_values) - pen; qmax = min(int(rate * H), max(1, round(rate * 6)), values['demand_restock_cap'])
        E[s] = (um([u for u in us if u.get('grade') in 'AB'] or us, P, plan_values) - pen, qmax - have[s] if em >= values['purchase_margin'] or (s in REG and em > values['regular_margin']) else 0, round(em * n3))
    ac[BASE[0]] += 99; V = [s for s, c in ac.most_common() if s in E and E[s][0] > 0]; O = {s: R2[s] // 24 for s in V if ac[s] > 4 < R2[s] // 12 and not ab[s]}; AN = V[:6] + [*O]
    priority = PO.get('order') or ()
    OR = priority or [BASE[0], *O]
    candidates = {s for s in miss if s not in BASE and s not in FOOD and s not in handled and not have[s]}
    catalog = G('catalog', J) if candidates else []
    kind = {item['sku']: item.get('kind') for item in catalog if item['sku'] in candidates}
    short_shelf = {item['sku'] for item in catalog if kind.get(item['sku']) == 'food'
                   and item.get('shelf_hours') is not None and item['shelf_hours'] <= 24}
    miss_trials = sorted((s for s in candidates if kind.get(s) in ('food', 'goods')),
                         key=lambda s: (-miss[s]['24h'], -miss[s]['6h'], s))
    try: previous = f.get('previous', {}) if a.get('dry') else J('restock')
    except (OSError, ValueError): previous = {}
    trial_window = previous.get('miss_trial_window') or {}
    same_window = rr.get('closes_at') and trial_window.get('end') == cl
    tried = trial_window.get('skus', []) if same_window else []
    results = trial_window.get('results', {}) if same_window else {}
    margin_retry = {s: v for s, v in previous.get('miss_margin', {}).items()
                    if v['until'] > now or v['window'] == trial_window.get('end')}
    unavailable = {s: ts for s, ts in previous.get('miss_supply_absent', {}).items()
                   if 0 <= now - ts <= 86400}
    paused = {s for s in miss_trials if margin_retry.get(s, {}).get('until', 0) > now}
    cooling = {
        s for s, entry in previous.get('quote_retry', {}).items()
        if entry[0] + values['quote_cooldown_s'] > now
        and entry[1] in ('pile', 'shelf<24h')
        and entry[2] >= values['quote_cooldown_windows']
    }
    ready = [s for s in miss_trials
             if s not in short_shelf and s not in tried and s not in paused
             and s not in unavailable and s not in cooling]
    trial_limit = values.get('miss_trial_limit', 4)
    baseline_slots = max(0, 2 - len(tried))
    plan_slots = max(0, trial_limit - len(tried))

    def additional_trial_supported(sku):
        if kind[sku] != 'goods':
            return True
        stat = values['purchase_price_stat']
        price = max((p.get(stat, 0) for p in pr.get(sku, {}).values()), default=0)
        rate = .05 * recent_sales(sku)
        # Use the listed market price as an upper bound on cost and the same
        # demand rate as the inventory plan to estimate holding charges.
        return bool(price and rate and price * .005 / rate <= values['trial_margin'])

    trials = (ready[:baseline_slots] + [
        s for s in ready[baseline_slots:] if additional_trial_supported(s)
    ])[:plan_slots]
    def row(s, q, cap, score=0, anchor=False, trial=0):
        return dict(sku=s, qty=q, cap=cap, score=score, reg=not trial and s in REG, anchor=anchor, trial=trial, asks=ac[s])
    rows = [row(s, 1, 2, trial=1) for s, c in ac.most_common(8) if s not in E and s != SPINACH and s not in miss_trials and s in pr and c >= 2 and have[s] < 2]
    for s, (ea, q, sc) in E.items():
        A = s in AN
        if s == BASE[0]:
            T = PC[s]; q = min(max(q, 3 - ab[s] if A else 0, int(A and ea > 0)), T - have[s])
        else:
            T = min(PC.get(s) or PC.get('') or values['anchor_restock_cap' if A else 'normal_restock_cap'], max(-(-R[s] // 6), A or s in REG, O.get(s, 0))); q = min(max(q, 3 - ab[s] if A else 0), T - ab[s])
            if s in AB_FLOOR and not ab[s] and ea > 0 and q < 1: q = T = 1; A = True
        if s != SPINACH and q > 0: rows.append(row(s, q, T, sc, A))
    if not have[SPINACH] and max(cnt.get(SPINACH) or [0]) >= now - 10800: rows.append(row(SPINACH, 1, 1, trial=1))
    rows.extend(row(s, 1, 1, trial=1) for s in trials)
    plan = sorted(rows, key=lambda p: ([*OR, p['sku']].index(p['sku']),
                                       -max(p['asks'], miss.get(p['sku'], {}).get('24h', 0)),
                                       -p['anchor'], -p['trial'], -p['score']))
    selection_limits = {}
    if selection:
        try:
            categories = {item['sku']: item.get('kind') for item in G('catalog', J)}
        except (TypeError, ValueError, OSError, KeyError):
            categories = {}
        plan = []
        trial_requests = set(a.get("trial_skus") or ())
        if trial_requests:
            policy = run_path("../meta/agent/harness/assortment.py")
            trial_requests.intersection_update(policy["eligible_trials"](Path("."), now))
        for sku, quantity in selection.items():
            if categories.get(sku) not in ('food', 'goods'):
                selection_limits[sku] = '품목 종류 자료 없음'
                continue
            if public is None and not f:
                selection_limits[sku] = "공개 시장 비교가 갱신 대기"
                continue
            known_price = any(any(type(p.get(key)) in (int, float) and p[key] > 0 for key in ("p25", "median"))
                              for p in pr.get(sku, {}).values())
            if not known_price and public is not None and not complete_comparisons:
                selection_limits[sku] = "공개 비교가 72시간 자료 수집 중"
                continue
            if not known_price and (sku not in trial_requests or have[sku] or quantity != 1):
                selection_limits[sku] = "비교가 없음 · 실제 품절 문의와 재고 0개일 때 한 개만 시험 매입"
                continue
            plan.append(dict(row(sku, quantity, have[sku] + quantity), no_market_trial=not known_price))
    log = []; out = dict(waited=waited, plan=plan, log=log)
    quoted_units, confirmed = C(), C()
    held_c_at_start = {sku: quantity for (sku, grade), quantity in gc.items() if grade == "C"}
    bought_c = C()
    rejected_lot_sizes = collections.defaultdict(set)
    offered_keys = set()
    received_offer_expiries = {}
    lot_retry_at = {}
    quote_grades = []
    trial_quotes = []
    previous_rejected = previous.get("selection_rejected") or {}
    selection_rejected = {"opens_at": rr.get("opens_at"), "quotes": {}}
    if selection and previous_rejected.get("opens_at") == rr.get("opens_at"):
        selection_rejected["quotes"].update(previous_rejected.get("quotes") or {})
    if selection:
        requested_stock = {}
        for sku, quantity in selection.items():
            grade = (a.get('requested_grades') or {}).get(sku)
            held = gc[sku, grade] if grade else have[sku]
            sales, observed_hours = ((sold_grades[sku, grade], 24) if grade else (R[sku], 12))
            requested_stock[sku] = dict(
                held=held, grade=grade, sales=sales, sales_window_hours=observed_hours,
                held_hours=round(held * observed_hours / sales, 1) if sales else None,
                after_hours=round((held + quantity) * observed_hours / sales, 1) if sales else None,
            )
        out.update(quoted_units=quoted_units, selection_limits=selection_limits, quote_grades=quote_grades,
                   selection_rejected=selection_rejected, trial_quotes=trial_quotes, requested_stock=requested_stock)

    def rejected_quote_key(sku, quantity):
        constraints = {
            "sku": sku, "quantity": quantity, "market_prices": pr.get(sku),
            "stock": [[g, gc[sku, g], old[sku, g]] for g in ("A", "B", "C")],
            "policy": values, "rice_c_cap": rice_c_cap,
        }
        encoded = json.dumps(constraints, sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(encoded).hexdigest()
    if trials or tried or margin_retry:
        out['miss_trial_window'] = {'end': cl, 'skus': tried, 'results': results}
    if trials or margin_retry:
        out['miss_margin'] = margin_retry
    if trials or unavailable:
        out['miss_supply_absent'] = unavailable
    if paused:
        out['miss_paused'] = {s: margin_retry[s]['until'] for s in sorted(paused)}
    L = lambda **k: log.append(k)
    if a.get('dry'): return dict(out, late=over())
    rejected, seen, skips = [], {}, {}
    retry = previous.get('quote_retry', {})
    cooldown_reasons = ('pile', 'shelf<24h')
    retry = {s: entry for s, entry in retry.items()
             if entry[0] + values['quote_cooldown_s'] > now and entry[1] in cooldown_reasons}
    def quote(j):
        while not over():
            response = S(j)
            if response.status_code != 429:
                return response, None
            wait = max(1, float(response.json().get('wait', 10)) + .5)
            if over(wait):
                return None, wait
            time.sleep(wait)
        return None, None
    spent = 0; cap = float(inv.get('balance', 0)) * .25; rj = C()
    def sv():
        if preview:
            return
        for entry in log:
            if entry['sku'] in tried and ('skip' in entry or 'code' in entry):
                results[entry['sku']] = {k: entry[k] for k in ('skip', 'bought', 'code') if k in entry}
        with open('data/restock.json', 'w') as stream:
            json.dump(dict(out, quote_retry=retry), stream)
    # Give each SKU its first quote before taking a second quote on an anchor.

    def requested_attempts():
        current = list(plan)
        while current and not over():
            stamp = time.time()
            following = []
            attempted = False
            for planned in current:
                sku = planned['sku']
                if over():
                    return
                if planned.get("retry_at", 0) > stamp:
                    following.append(planned)
                    continue
                attempted = True
                before = len(log)
                yield planned
                if before == len(log):
                    selection_limits.setdefault(sku, skips.get(sku) or '견적을 낼 수 있는 수량 없음')
                    continue
                entry = log[-1]
                status = entry.get('code')
                if entry.get("paid") and not (type(status) is int and 200 <= status < 300 and entry.get("bought")):
                    return
                if type(status) is int and 200 <= status < 300 and entry.get("bought"):
                    confirmed[sku] += entry["bought"]
                    if quote_grades and quote_grades[-1]["log_index"] == len(log) - 1:
                        bought_c[sku] += quote_grades[-1]["grades"].count("C")
                    if confirmed[sku] < planned["qty"]:
                        following.append(planned)
                elif entry.get("try_again"):
                    following.append(dict(planned, retry_at=entry.get("retry_at", 0)))
            if following and not attempted:
                delay = max(0, min(p["retry_at"] for p in following) - time.time())
                if over(delay):
                    return
                if delay:
                    time.sleep(delay)
            current = following

    catalog_kinds = None
    for p in (plan if preview else requested_attempts()):
        s = p['sku']
        food = categories[s] == 'food'
        held_c = held_c_at_start.get(s, 0) + bought_c[s]
        c_reasons = []
        if food and s != BASE[0]:
            c_reasons.append("C 거절: 쌀 외 식품은 A/B만 허용")
        if held_c:
            c_reasons.append(f"C 거절: 보유 C {held_c}개")
        if s not in public_c_sold:
            c_reasons.append("C 거절: 시장 72h C 판매 0건" if complete_comparisons
                             else "C 거절: 시장 72h C 판매 확인 안 됨")
        maximum = min(p["qty"] - confirmed[s], 2 if c_reasons else 20)
        available = rejected_lot_sizes[s]
        sizes = range(maximum, 0, -1)
        current_time = time.time()
        ready = [size for size in sizes if lot_retry_at.get((s, size), 0) <= current_time]
        if not ready:
            earliest = min((lot_retry_at[(s, size)] for size in sizes), default=quote_deadline)
            L(sku=s, skip="같은 견적이 아직 유효합니다", retry_at=earliest,
              try_again=not over(max(0,earliest-current_time)))
            continue
        q = next((size for size in ready if size not in available), 0)
        if not q:
            available.difference_update(ready)
            q = ready[0]
        quote_key = rejected_quote_key(s, q) if selection else None
        prior_rejection = selection_rejected["quotes"].get(quote_key, {})
        if quote_key not in offered_keys and prior_rejection.get("until", 0) > time.time():
            if q>1:
                rejected_lot_sizes[s].update(range(q,21))
            L(sku=s, skip="동일 견적 재요청 생략", previous_skip=prior_rejection["reason"], try_again=q>1)
            continue
        if not preview and s in trials and not over():
            tried.append(s)
            sv()
        r, rate_wait = (None, None) if over() else quote({'sku': s, 'qty': q})
        if r is None:
            stopped = time.time()
            L(sku=s, skip='time budget', elapsed_s=round(stopped - t0, 2),
              quote_budget_left_s=round(max(0, quote_deadline - stopped), 2),
              supply_wait_s=rate_wait)
            break
        if r.status_code != 402:
            seen[s] = None
            if s in trials:
                margin_retry.pop(s, None)
                error = r.text.lower()
                if r.status_code in (400, 404) and any(x in error for x in (
                    'unknown sku', 'sku not found', 'sku not available',
                )):
                    unavailable[s] = now
                    L(sku=s, code=r.status_code, skip='공급 없음', body=r.text[:99])
                    continue
            L(sku=s, code=r.status_code, body=r.text[:99]); continue
        offered_keys.add(quote_key)
        no_market_trial = p.get("no_market_trial", False)
        prices = pr.get(s, {})
        stat = values['purchase_price_stat']
        if public is not None:
            stat = 'median'
        elif s == BASE[0]:
            prices = rice_prices(prices, values, 'median')
            stat = 'rice_target'
        quote_values = dict(values, purchase_price_stat=stat, public_comparison=public is not None)
        z = r.json(); zu = z.get('units') or [{}]; lm = um(zu, prices, quote_values); y = z['pay']
        if selection:
            offered = z.get('units') or []
            size = len(offered)
            if not 0 < size <= q:
                L(sku=s, skip='공급 견적 수량 불일치'); continue
            requested_lot = q
            q = size
        quote_age = [{"grade": u.get("grade"), "held_12h": old[s, u.get("grade")],
                      "hours_left": (round((float(u["expires_at"]) - time.time()) / 3600, 1)
                                     if u.get("expires_at") else None)} for u in zu]
        offer_id = z.get("quote")
        if not isinstance(offer_id, str) or not offer_id:
            L(sku=s, skip="견적 ID 확인 불가")
            continue
        if offer_id in received_offer_expiries:
            earliest = max(time.time()+1, received_offer_expiries[offer_id])
            lot_retry_at[s, requested_lot] = earliest
            L(sku=s, skip="같은 견적 ID 재수신", try_again=True)
            continue
        expiry = z.get("expires_at")
        received_offer_expiries[offer_id] = expiry if type(expiry) in (int, float) else time.time()+120
        quoted_units[s] += len(zu)
        total = z["total"]
        if type(total) not in (int, float) or not 0 < total < float("inf"):
            L(sku=s, skip="견적 결제액 확인 불가")
            continue
        w = 'time budget' if over() else '25%' if spent + z['total'] > cap else ''
        checks = []
        trial_floor = None
        if no_market_trial and not w:
            unit = zu[0]
            cost = unit.get("cost")
            grade = unit.get("grade")
            if len(zu) != 1 or type(cost) not in (int, float) or not 0 < cost < float("inf"):
                w = "시험 견적 단위·원가 미확인"
            elif grade not in ("A", "B", "C"):
                w = "시험 견적 등급 미확인"
            elif type(z["total"]) not in (int, float) or not 0 < z["total"] <= inv.get("balance", 0) - spent:
                w = "시험 견적 잔고 확인"
            else:
                multiplier = max(Decimal("1.03"), Decimal(str(values["food_floor_multiple"])))
                add = max(300, values["food_floor_add"])
                trial_floor = int(((Decimal(str(cost)) * multiplier + add) / 10).to_integral_value(
                    rounding=ROUND_CEILING)) * 10
        if trial_floor is not None and trial_floor * .99 - 210 < zu[0]['cost']:
            w = '시험 매입 바닥가 순수입이 단위 원가 미만'
        payment_unit = []
        if selection:
            total_declared = sum(unit.get("cost") or 0 for unit in zu)
            payment_unit = [z["total"]*(unit.get("cost") or 0)/total_declared if total_declared>0 else z["total"]/len(zu)
                            for unit in zu]
        if selection and not w:
            drawn_c = sum(unit.get("grade") == "C" for unit in zu)
            if drawn_c:
                checks.extend(c_reasons)
                if s == BASE[0] and held_c + drawn_c > rice_c_cap:
                    checks.append(f"쌀 C등급 보유·확정 {held_c}개 + 견적 {drawn_c}개 > 한도 {rice_c_cap}개")
            for unit in zu:
                grade, cost = unit.get("grade"),unit.get("cost")
                market_price = prices.get(grade,{}).get(stat,0)
                if type(cost) not in (int,float) or not 0<cost<float("inf") or grade not in ("A","B","C"):
                    checks.append("견적 단위 원가 또는 등급 자료 없음")
                    continue
                if no_market_trial:
                    continue
                floor=cost*values["food_floor_multiple"]+values["food_floor_add"]
                if food and (not market_price or market_price < floor):
                    checks.append(f"{grade} 시장가 {market_price:,.0f} < 하한 {floor:,.0f}")
                if not market_price or market_price*.99-210 <= cost:
                    checks.append(f"{grade} 수수료 뒤 {market_price*.99-210:,.0f} ≤ 단위 원가 {cost:,.0f}")
            if checks:
                w = "food quote" if food else "live margin insufficient"
        expensive_c = [u for u in zu if u.get('grade') == 'C'
                       and float(u.get('cost') or 0) >= goods_c_max_cost]
        if expensive_c:
            if catalog_kinds is None and any(not u.get('kind') for u in expensive_c):
                try: items = catalog if candidates else G('catalog', J)
                except (OSError, ValueError): items = []
                catalog_kinds = {item['sku']: item.get('kind') for item in items} if isinstance(items, list) else {}
            offer_kinds = {u.get('kind') or (catalog_kinds or {}).get(s) for u in expensive_c}
            if 'goods' in offer_kinds:
                w = 'goods C cost cap'
                checks.append(f"C 공산품 원가 {max(float(unit['cost']) for unit in expensive_c):,.0f} ≥ {goods_c_max_cost:,}")
            elif offer_kinds - {'food'}:
                w = 'C cost cap: unknown kind'
        if s in trials:
            prior = margin_retry.pop(s, {})
            if rr.get('closes_at') and w.startswith('live margin '):
                last_window = prior.get('window', 0)
                consecutive = (last_window == trial_window.get('end')
                               and 0 < cl - last_window <= MAX_NEIGHBOR_WINDOW_GAP_S)
                margin_retry[s] = {'window': cl, 'until': cl + MISS_MARGIN_PAUSE_S if consecutive else 0}
        if selection and not w and over():
            w = 'time budget'
        detail = rejection(s, w or 'quote', zu, prices, lm, quote_values)
        comparison = [{"grade": grade, "cost": cost, "basis": basis, "market": market,
                       "floor": floor, "market_margin": net, "n": n}
                      for grade, cost, basis, market, n, floor, net in detail[3]]
        for index, entry in enumerate(comparison):
            floor = entry["floor"]
            market_price = entry["market"]
            actual = payment_unit[index] if payment_unit else z["total"] / len(zu)
            cost = entry["cost"]
            entry["quote_payment_per_unit"] = cost
            entry["allocated_lot_payment"] = round(actual, 2)
            entry["market_margin_after_payment"] = round(market_price * .99 - 210 - cost, 2) if market_price else None
            entry["floor_margin"] = round(floor * .99 - 210 - cost, 2) if floor else None
        extras = {key:value for key,value in z.items()
                  if "storage" in key.casefold() and type(value) in (int,float)}
        stock_extras = {key:value for key,value in inv.items()
                        if "storage" in key.casefold() and type(value) in (int,float)}
        observation = dict(sku=s, quantity=q, units=quote_age, comparison=comparison,
                           total_payment=total, above_unit_cost=round(total-total_declared,2),
                           storage_fields=extras, inventory_storage_fields=stock_extras,
                           balance_pct=round(100 * (spent + z["total"]) / inv["balance"], 2)
                           if inv.get("balance", 0) > 0 else None,
                           pass_checks=not bool(w), reasons=checks or ([w] if w else []))
        out.setdefault("quote_observations", []).append(observation)
        if selection and public is not None and not a.get("dry"):
            try:
                with open("data/standing_buy/quote_observations.jsonl", "a", encoding="utf-8") as stream:
                    stream.write(json.dumps(dict(observation, ts=time.time(), total=z["total"],
                                                 window=rr.get("opens_at"), preview=preview), ensure_ascii=False) + "\n")
            except OSError:
                pass
        if preview:
            L(sku=s, skip=w or None)
            continue
        reason = w if w in cooldown_reasons else None
        seen[s] = reason if seen.get(s, reason) == reason else None
        if w:
            payment = {key: y[key] for key in ('to', 'wei', 'data') if key in y}
            quote_details = dict(total=z['total'], pay=payment, unit_count=len(z.get('units') or ()))
            evidence = rejection(s, w, zu, prices, lm, quote_values)
            rejected.append([*evidence, quote_details])
            if a.get('record_rejections'):
                save_rejection(evidence, s, checks or [w], pr.get(s, {}), inv, J, time.time(), cl)
            if quote_key and (w in ('food quote', 'goods C cost cap', 'C cost cap: unknown kind')
                              or w.startswith('live margin ')):
                expiry = z.get("expires_at")
                until = min(cl, expiry) if type(expiry) in (int, float) else cl
                selection_rejected["quotes"][quote_key] = {"reason": w, "until": until}
            retryable = (w in ("food quote", "goods C cost cap", "25%")
                         or w.startswith("live margin "))
            if retryable:
                rejected_lot_sizes[s].add(requested_lot)
            c_explanation = " / ".join(reason for reason in checks if reason.startswith("C 거절:"))
            L(sku=s, skip=c_explanation or w, try_again=retryable and spent < cap)
            rj[s] += 1
            continue
        if no_market_trial:
            trial_quotes.append({"log_index": len(log), "sku": s, "grade": zu[0]["grade"],
                                 "unit": zu[0].get("unit"), "floor": trial_floor})
        if selection:
            quote_grades.append({"log_index": len(log), "sku": s, "grades": [u.get("grade") or "미확인" for u in zu]})
        tx = kit.pay(y['to'], y['wei'], y.get('data', '0x'), 'shop'); L(sku=s, paid=z['total'], tx=tx); sv()
        for _ in range(2):
            try: c = S({'quote': z['quote'], 'tx_hash': tx}); break
            except Exception: c = None
        log[-1].update(bought=q, code=c and c.status_code); spent += z['total']; ab[s] += q
        if s == BASE[0]:
            have[s] += q
            if zu[0].get('grade') == 'C':
                gc[s, 'C'] += q
        sv()
    if rejected:
        out = dict(quote_fields='sku reason lot_margin [grade cost comparison price n floor unit_margin] {total pay unit_count}',
                   quote_rejections=rejected, **out)
    if rr.get('closes_at'):
        for s, reason in seen.items():
            end, previous, count = retry.get(s, (0, None, 0))
            if end == cl and reason != previous: reason = None
            retry[s] = [cl, reason, (count + (end != cl) if reason == previous else 1) if reason else 0]
    out = dict(quote_run=dict(quoted=list(seen), skipped=skips,
                              budget=any(j.get('skip') == 'time budget' for j in log)), **out)
    sv(); return out

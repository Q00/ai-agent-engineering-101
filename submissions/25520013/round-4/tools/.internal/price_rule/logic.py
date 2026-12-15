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
    return _public_result('price_rule', data)


run.native = lambda args, kit: _native_run(args, kit)

import fcntl, os, json, time, math
from pathlib import Path
from runpy import run_path
from decimal import Decimal
from datetime import datetime


CLEARANCE_AT = datetime.fromisoformat("2026-12-14T12:00:00+09:00").timestamp()
ROUND_END = datetime.fromisoformat("2026-12-14T23:59:00+09:00").timestamp()
REFRIGERATOR_UNIT = "u-f35014b5055f"
REFRIGERATOR_SKU = "G4e4eabdb"
REFRIGERATOR_RULE = "owner_refrigerator_clearance"
REFRIGERATOR_MIN = 212


def refrigerator_clearance(unit):
    """The approved C-grade refrigerator serial, at the integer fee floor."""
    if (unit.get("unit"), unit.get("sku"), unit.get("kind"), unit.get("grade"), unit.get("cost")) == (
            REFRIGERATOR_UNIT, REFRIGERATOR_SKU, "goods", "C", 246220):
        return REFRIGERATOR_MIN
    return None


def supplied_at(unit, now):
    return (((unit.get("cert") or {}).get("cert") or {}).get("supplied_at")
            or unit.get("received_at") or unit.get("supplied_at") or now)


def goods_clearance_floor(cost, days, values):
    if days < values.get("goods_clear_after_days", 2):
        return None
    minimum = values.get("goods_clear_min_fraction", .40)
    if days > values.get("goods_clear_long_days", 7):
        minimum = values.get("goods_clear_long_min_fraction", .10)
    fraction = max(minimum, 1 - values.get("goods_clear_daily_drop", .12)
                   * (days - values.get("goods_clear_after_days", 2)))
    return math.ceil(round(cost * fraction, 6) / 10) * 10


def goods_unit_floor(unit, values, now, trial_floor=None):
    """Minimum offer for a single item identified as goods by the caller."""
    exception = refrigerator_clearance(unit)
    if exception is not None and now < ROUND_END:
        return exception
    cost = unit["cost"]
    days = (now - float(supplied_at(unit, now))) / 86400
    aged = goods_clearance_floor(cost, days, values)
    minimum = aged if aged is not None else math.ceil((Decimal(str(cost)) + 210) / Decimal(".99") / 10) * 10
    return max(minimum, trial_floor or 0)


def closing_sale_floor(unit, kind, values, now):
    cost = unit.get("cost")
    if not CLEARANCE_AT <= now < ROUND_END or kind != "food" or not cost:
        return None
    return max(10, math.ceil(Decimal(str(cost)) * Decimal(".40") / 10) * 10)

def read_thresholds(fixture):
    if 'thresholds' in fixture:
        return fixture['thresholds']
    lock = os.open('data', os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(lock, fcntl.LOCK_SH)
        with open('data/policy.json') as policy:
            return json.load(policy)['thresholds']
    finally:
        os.close(lock)

def _native_run(args, kit):
    if args.get('dry'):
        return _price_inventory(args, kit)
    with open('data/prices.lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _price_inventory(args, kit)


def trial_floor_lookup(now):
    journal = Path("data/standing_buy/trial_buys.jsonl")
    records = run_path("../meta/agent/harness/assortment.py")["trial_journal"](Path("."), now) if journal.is_file() else []
    linked = {record["unit"]: record["floor"] for record in records if record.get("unit")}
    unlinked = [record for record in records if not record.get("unit")]

    def trial_floor(unit):
        return linked.get(unit["unit"]) or next(
            (record["floor"] for record in unlinked
             if record["sku"] == unit["sku"] and record.get("grade") == unit.get("grade", "C")
             and abs(float(supplied_at(unit, now)) - record["ts"]) <= 180), None)
    return trial_floor


def _price_inventory(args, kit):
    dry = args.get('dry', False)
    f = args.get('fixture', {}) if dry else {}
    values = read_thresholds(f if dry else {}); stat = values['price_stat']
    stock = f['stock'] if 'stock' in f else json.load(open('data/stock.json'))
    cat = f['catalog'] if 'catalog' in f else json.load(open('data/catalog.json'))
    if isinstance(cat, list): cat = {x.get('sku'): x for x in cat}
    tr = f['trend'] if 'trend' in f else (json.load(open('data/trend.json')) if os.path.exists('data/trend.json') else {})
    us = stock.get('units', stock) if isinstance(stock, dict) else stock; out = {}; now = f.get('now', time.time())
    requested = args.get('requested')
    missing_only = args.get('missing_only') is True
    if not (dry or requested or missing_only):
        return {'error': '가격 변경은 품목·등급·가격을 지정합니다'}
    prior = f.get('prices') if dry else None
    if prior is None and (requested or missing_only):
        try:
            with open('data/prices.json') as stream:
                prior = json.load(stream)
        except FileNotFoundError:
            prior = {}
        except ValueError:
            if not missing_only:
                raise
            prior = {}
    if not isinstance(prior, dict):
        prior = {}
    if missing_only:
        remaining = sum(not (isinstance(prior.get(u["unit"]),dict)
                        and type(prior[u["unit"]].get("price")) is int and prior[u["unit"]]["price"]>0)
                        for u in us)
        return {"file":"data/prices.json","units":0,"remaining":remaining}
    chosen = {}
    trial_floor_for = trial_floor_lookup(now)
    for u in us:
        sku = u['sku']; cost = float(u['cost']); c = cat.get(sku, {}); lp = float(c.get('list_price', cost + values['formula_cost_min_add'])); g = u.get('grade', 'C')
        qs = tr.get('prices', {}).get(sku, {}); q = qs.get(g, {}); e = u.get('expires_at'); h = (float(e) - now) / 3600 if e else None
        sup = ((u.get('cert') or {}).get('cert') or {}).get('supplied_at') or u.get('received_at') or now
        gd = not e and (now - float(sup)) / 3600 >= 24
        stuck = gd or g == 'C' and ((now - float(sup)) / 3600 >= 12 or (h is not None and h <= 48))
        if q.get('n', 0) >= values['price_min_samples'] and stat in q: p = float(q[stat]); rule = 'market25' if stat == 'p25' else 'market50'
        else: p = min(lp * values['list_price_factor'], max(cost * values['formula_cost_multiple'] + values['formula_cost_add'], cost + values['formula_cost_min_add'])); rule = 'formula'
        rice = sku == 'G08f8a849' and not stuck
        if rice and q.get('n', 0) >= values['price_min_samples'] and q.get('median'):
            p = q['median'] * {'A': .99, 'B': 1.10}.get(g, 1)
            rule = 'market50'
        ref = qs.get('B', {}).get(stat, 0) * values['margin_grade_b_factor'] or qs.get('A', {}).get(stat, 0) * values['margin_grade_a_factor']
        if stuck and rule == 'formula' and ref: p = ref
        if gd and rule == 'formula' and not ref: p = 0
        cb = qs.get('B', {}).get(stat, 0) * .95 or qs.get('A', {}).get(stat, 0) * .85
        if rice and g == 'C':
            b, a = qs.get('B', {}), qs.get('A', {})
            cb = (b.get('median', 0) * 1.10 * .95 if b.get('n', 0) >= values['price_min_samples'] else 0) or (a.get('median', 0) * .99 * .85 if a.get('n', 0) >= values['price_min_samples'] else 0) or cb
        if g == 'C' and cb and cb < p: p = cb; rule = 'capC'
        fl = math.ceil((cost + 210) / .99 / 10) * 10 if stuck or g == 'C' else cost * values['food_floor_multiple'] + values['food_floor_add']
        p = min(p, lp * values['list_price_factor']); p = max(p, fl)
        if stuck: rule = 'clearG' if gd else 'clearC'
        kind = u.get('kind') or c.get('kind')
        trial_floor = trial_floor_for(u)
        goods_floor = goods_unit_floor(u, values, now, trial_floor) if kind == 'goods' else None
        serial_exception = kind == 'goods' and now < ROUND_END and refrigerator_clearance(u) is not None
        if serial_exception:
            p, rule = goods_floor, REFRIGERATOR_RULE
        elif goods_floor is not None and (now - float(supplied_at(u, now))) / 86400 >= values['goods_clear_after_days']:
            p, rule = goods_floor, 'clearG2'
        if h is not None:
            expiry_hours = values['food_expiry_hours'] if kind != 'goods' else 8
            if h <= expiry_hours: p = min(p, cost * .7); rule = 'expiry8'
            elif h <= 24: p = min(p, cost + 300); rule = 'expiry24'
        price = round(p / 10) * 10
        # Only expiry8 can price food below its floor. Apply the floor after rounding.
        if rule != 'expiry8' and (kind == 'food' or (not kind and h is not None)):
            floor = Decimal(str(u['cost'])) * Decimal(str(values['food_floor_multiple'])) + values['food_floor_add']
            if price < floor:
                price = math.ceil(floor / 10) * 10
        if goods_floor is None and trial_floor is not None:
            price = max(price, trial_floor)
        if goods_floor is not None:
            price = goods_floor if serial_exception else max(price, goods_floor)
        out[u['unit']] = {'sku': sku, 'price': price, 'cost': u['cost'], 'rule': rule}
        if requested:
            key = u['unit']
            if (sku == requested['sku'] and g == requested['grade']
                    and requested.get("unit", key) == key):
                proposed = requested['credits']
                phase_floor = closing_sale_floor(u, kind or ("food" if h is not None else None), values, now)
                if goods_floor is not None:
                    proposed = max(proposed, goods_floor)
                    if serial_exception:
                        out[key]['rule'] = REFRIGERATOR_RULE
                elif phase_floor is not None:
                    proposed = max(proposed, phase_floor)
                    out[key]['rule'] = 'closing_clearance'
                else:
                    if rule != 'expiry8' and (kind == 'food' or (not kind and h is not None)):
                        proposed = max(proposed, math.ceil(floor / 10) * 10)
                    if trial_floor is not None:
                        proposed = max(proposed, trial_floor)
                out[key]['price'] = proposed
                out[key]['source'] = 'model'
                chosen[key] = proposed
            else:
                if key in prior:
                    out[key] = prior[key]
                else:
                    del out[key]
    if requested and not chosen:
        return {'error': '해당 품목·등급의 실재고가 없습니다'}
    if not dry:
        with open('data/prices.next', 'w', encoding='utf-8') as stream:
            json.dump(out, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace('data/prices.next', 'data/prices.json')
    if requested:
        return {'units': len(chosen), 'min': min(chosen.values()), 'max': max(chosen.values())}
    if dry and args.get('fixture'):
        return out
    rules = {rule: sum(r['rule'] == rule for r in out.values())
             for rule in sorted({r['rule'] for r in out.values()})}
    return {'file': 'data/prices.json', 'units': len(out), 'rules': rules}

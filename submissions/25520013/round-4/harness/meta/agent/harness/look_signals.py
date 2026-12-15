"""Read-only quick observations assembled for the shop's look tool."""

from decimal import Decimal



def demand_signals(fixture, kit, now, dry):
    if dry:
        return fixture.get("asks", {}), fixture.get("repeat_asks", [0, 0])
    path = "toolsrc/demand_map/logic.py"
    module = runpy.run_path(path)
    inquiries = list(module["demand_rows"]())
    calculate = getattr(module["run"], "native", module["run"])
    asks = calculate({"dry": True, "fixture": {"demand": inquiries, "now": now}}, kit)
    buyers = read("data/regulars.json", {}).get("buyers", {})
    repeat = [row for row in inquiries if isinstance(row, dict) and
              isinstance(row.get("ts"), (int, float)) and now - 21600 <= row["ts"] <= now
              and buyers.get(row.get("from"), {}).get("our_n", 0) >= 2]
    return asks, [len(repeat), sum(row.get("skus_offered") == [] for row in repeat)]


def product_label(names, sku, grade):
    name = names.get(sku) or sku or "품목명 미확인"
    return f"{name}({sku}) {grade or '등급 미지정'}"


def expiry_choices(units, prices, values, reserved, now):
    cutoff = values.get("food_expiry_hours", 8)
    minimum = Decimal(str(values.get("food_floor_multiple", 1.03)))
    extra = Decimal(str(values.get("food_floor_add", 300)))
    selected = []
    for unit in units:
        item = unit.get("unit")
        end = unit.get("expires_at")
        if not end or unit.get("kind") == "goods" or not unit.get("cost"):
            continue
        hours = (float(end) - now) / 3600
        if not 0 < hours <= 8 or reserved.get(item, {}).get("until", 0) > now:
            continue
        quoted = prices.get(item, {}).get("price")
        cost = Decimal(str(unit["cost"]))
        floor = math.ceil((cost * minimum + extra) / 10) * 10
        expiry = round(float(cost) * .7 / 10) * 10 if hours <= cutoff else None
        selected.append({"sku": unit.get("sku"), "grade": unit.get("grade"), "hours": round(hours, 1),
                         "price": quoted, "floor": floor, "expiry_reference": expiry})
    return sorted(selected, key=lambda row: row["hours"])


def show_expiry(item, names):
    label = product_label(names, item["sku"], item["grade"])
    price = f"{item['price']:,}" if isinstance(item["price"], (int, float)) else "미등록"
    exception = (f", 임박 기준 {item['expiry_reference']:,}" if item["expiry_reference"] is not None
                 else ", 일반 하한 적용")
    return f"{label} 1개 {item['hours']:g}h · 현재 {price}, 일반 하한 {item['floor']:,}{exception}크레딧"


def leader_gap(leader, ours, now, dry=False, fixture=None):
    if not leader:
        return None
    if dry:
        return (fixture or {}).get("leader_gap")
    wallet = next((r for r in reversed(list(rows("../../r4-rank/balances.jsonl", 262144)))
                   if isinstance(r.get("ts"), (int, float)) and now - r["ts"] <= 3600), {})
    balances = wallet.get("data") or {}
    a = (balances.get(leader) or {}).get("credits")
    b = (balances.get(ours) or {}).get("credits")
    cash = round(a - b) if isinstance(a, (int, float)) and isinstance(b, (int, float)) else None
    ledger = "../meta/agent/cache/ledger_tail.jsonl"
    try:
        with Path(ledger).open() as stream:
            events = [json.loads(line) for line in stream]
        end = events[-1]["ts"]
        if events[0]["ts"] > end - 86400 or now - end > 10800:
            return cash, None, 0, 0
        hydrate = runpy.run_path("../meta/agent/sealed_ledger.py")["hydrate"]
        aliases = {}
        boards = list(rows("../../r4-rank/board.jsonl", 196608))
        for shop in (boards[-1].get("data", {}).get("shops", []) if boards else []):
            if shop.get("card"):
                aliases[str(shop["card"]).split("/.well-known")[0].rstrip("/")] = shop.get("name")
        totals = {ours: 0, leader: 0}
        unseen = {ours: 0, leader: 0}
        for event in events:
            if event.get("kind") != "settle" or not end - 86400 < event["ts"] <= end:
                continue
            data = event["data"]
            shop = str(data.get("shop") or "").rstrip("/")
            name = ours if "<shop-public-url>" in shop else aliases.get(shop, shop)
            if name not in totals:
                continue
            amount = hydrate(event, "data/archive/sealed")["data"].get("amount") if name == ours else data.get("amount")
            if isinstance(amount, (int, float)):
                totals[name] += amount
            else:
                unseen[name] += 1
        return cash, round(totals[leader] - totals[ours]), unseen[leader], unseen[ours]
    except (OSError, ValueError, IndexError, KeyError):
        return cash, None, 0, 0


def show_gap(leader, gap):
    if not gap:
        return f"1위 {leader or '미확인'} · 잔고/24h 매출 차 자료 없음"
    cash, revenue, lead_unknown, own_unknown = gap
    def amount(value):
        return f"{value:+,}" if isinstance(value, (int, float)) else "미확인"
    partial = f" · 금액 미공개 1위 {lead_unknown}건/우리 {own_unknown}건" if lead_unknown or own_unknown else ""
    return f"1위 {leader} · 공개 잔고 차 {amount(cash)} · 24h 확인매출 차 {amount(revenue)}크레딧{partial}"


def forge_observation(experience):
    rows = experience.get("forged", [])
    return " / ".join(f"{r['name']} {r.get('last', '미사용')} {r.get('outcome', '결과 대기')}" for r in rows[:2])


def compact(lines, options):
    # Each product line is whole. Ship subsequent context to the full snapshot
    # when the fixed result budget cannot include all of it.
    footer = f"선택: {', '.join(dict.fromkeys(options[:3]))}"
    priority, tail = [], "\n상세 data/look.json\n"
    for line in lines:
        if len("\n".join([*priority, line])) + len(footer) + len(tail) <= 800:
            priority.append(line)
    text = "\n".join(priority)
    return text + (tail if len(priority) < len(lines) else "\n") + footer

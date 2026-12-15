"""Read-only market, unit turnover and supply evidence for the shop agent."""
from collections import Counter, defaultdict
from decimal import Decimal
import fcntl
import json
from math import ceil
from pathlib import Path
from statistics import median
import time

from harness import assortment, metrics, missed_demand, next_tools, public_comparisons, sellthrough, price_rankings, desk_observation
from item_economics import net_sale
from market_metrics import OURS, finite_amount, ours
import scorecard
from sealed_ledger import hydrate_rows

HOUR = 3600
DAY = 24 * HOUR
OBSERVATION = "data/market_observations.json"


def latest(path):
    """Read one complete record from the rank logger without loading its history."""
    with path.open("rb") as stream:
        size = stream.seek(0, 2)
        length = min(size, 1 << 20)
        while length:
            stream.seek(size - length)
            content = stream.read()
            if size > length:
                content = content.partition(b"\n")[2]
            for line in reversed(content.splitlines()):
                try:
                    return json.loads(line)
                except ValueError:
                    continue
            if size == length:
                break
            length = min(size, length * 2)
    return {}


def shop_name(data, aliases):
    address = str(data.get("shop", "")).rstrip("/")
    return OURS if ours(data) else aliases.get(address, address)


def throughput(events, board, shops, balances, now, coverage, prior_balances=None):
    aliases = {str(row["url"]).rstrip("/"): row["name"] for row in shops
               if row.get("url") and row.get("name")}
    aliases.update({str(row["data"]["url"]).rstrip("/"): row["data"]["name"]
                    for row in events if row["kind"] == "join" and row["data"].get("url")
                    and row["data"].get("name")})
    summaries = defaultdict(Counter)
    sku_sets = defaultdict(set)
    for event in events:
        if not now - DAY <= event["ts"] < now:
            continue
        data = event["data"]
        name = shop_name(data, aliases)
        row = summaries[name]
        if event["kind"] == "supply":
            row["bought"] += data.get("qty") or 0
            if data.get("sku"):
                sku_sets[name].add(data["sku"])
            else:
                row["supply_without_sku"] += 1
        if event["kind"] == "settle":
            row["sales"] += 1
            amount = finite_amount(data)
            row["unpriced_sales"] += amount is None
            row["visible_revenue"] += amount or 0

    def row(name, rank=None):
        data = summaries[name]
        wallet = (balances.get(name) or {}).get("credits")
        prior = ((prior_balances or {}).get(name) or {}).get("credits")
        cash_gain = round(wallet - prior) if wallet is not None and prior is not None else None
        return dict(name=name, rank=rank, bought=data["bought"], breadth=len(sku_sets[name]),
                    sales=data["sales"], supply_without_sku=data["supply_without_sku"], wallet=wallet, cash_gain=cash_gain,
                    visible_revenue=data["visible_revenue"], unpriced_sales=data["unpriced_sales"],
                    revenue=data["visible_revenue"] if coverage and not data["unpriced_sales"] else None)

    ranked = {s.get("rank"): s.get("name") for s in board if type(s.get("rank")) is int and s.get("name")}
    own_rank = next((rank for rank, name in ranked.items() if name == OURS), None)
    own = row(OURS, own_rank)
    def compare(rank):
        peer = row(ranked[rank], rank)
        for key in ("wallet", "cash_gain", "revenue", "visible_revenue"):
            a, b = peer[key], own[key]
            peer[key + "_gap"] = round(a - b) if a is not None and b is not None else None
        return peer
    peers = [compare(rank) for rank in (1, 8) if rank in ranked]
    top = [rank for rank, name in ranked.items() if rank <= 8 and rank not in {1, 8} and name != OURS]
    leading = sorted(top, key=lambda rank: (-summaries[ranked[rank]]["sales"], rank))
    return dict(own=own, peers=peers, throughput_peers=[compare(rank) for rank in leading[:2]])


def turnover(events, book, stock, now):
    candidates, exits, exact_cost, groups = {}, {}, {}, defaultdict(list)
    start = now - DAY
    holding = {row["unit"] for row in stock if row.get("unit")}
    for snap in book:
        for status in ("bought", "sold", "expired"):
            for row in snap.get(status, ()):
                unit, sku = row.get("unit"), row.get("sku")
                if not unit or not sku:
                    continue
                if type(row.get("cost")) in (int, float):
                    exact_cost[unit] = row["cost"]
                if status == "expired":
                    exits.setdefault(unit, ("expired", snap["ts"], None))
                if status == "sold":
                    exits.setdefault(unit, ("sold", None, None))
                stamp = row.get("supplied_at")
                if type(stamp) in (int, float) and start <= stamp < now:
                    candidates[unit] = (sku, stamp)
    for event in events:
        data, stamp = event["data"], event["ts"]
        if not start <= stamp < now or not ours(data):
            continue
        if event["kind"] == "supply" and data.get("sku"):
            for unit in data.get("units") or ():
                candidates[unit] = (data["sku"], stamp)
        if event["kind"] == "settle" and data.get("unit"):
            exits[data["unit"]] = ("sold", stamp, finite_amount(data))
        if event["kind"] == "expire":
            for unit in data.get("units") or ():
                exits.setdefault(unit, ("expired", stamp, None))
    for unit, (sku, stamp) in candidates.items():
        status, exit_at, price = exits.get(unit, ("held" if unit in holding else "unresolved", now, None))
        lag = round((exit_at - stamp) / HOUR, 2) if exit_at is not None and exit_at >= stamp else None
        margin = round(net_sale(price) - exact_cost[unit], 2) if status == "sold" and price is not None and unit in exact_cost else None
        groups[sku].append(dict(unit=unit, bought_at=stamp, hours=lag, status=status, margin=margin))
    results = []
    for sku, units in groups.items():
        counts = Counter(row["status"] for row in units)
        sold_lag = [row["hours"] for row in units if row["status"] == "sold" and row["hours"] is not None]
        held_age = [row["hours"] for row in units if row["status"] == "held" and row["hours"] is not None]
        margins = [row["margin"] for row in units if row["margin"] is not None]
        results.append(dict(sku=sku, n=len(units), sold=counts["sold"], held=counts["held"],
                            expired=counts["expired"], unresolved=counts["unresolved"],
                            sold_hours=median(sold_lag) if sold_lag else None, sold_hours_n=len(sold_lag),
                            held_hours=median(held_age) if held_age else None,
                            realized_margin=median(margins) if margins else None, realized_margin_n=len(margins),
                            units=sorted(units, key=lambda row: (-row["bought_at"], row["unit"]))))
    return sorted(results, key=lambda row: (-row["n"], row["sku"]))


def buy_targets(action):
    args = action.get("args") or {}
    if action.get("action") != "buy" or args.get("mode") not in (None, "buy", "preview", "dry-run"):
        return []
    return [row["sku"] for row in args.get("items") or [] if isinstance(row, dict) and row.get("sku")]


def supply_resources(data, events, now, coverage):
    samples = defaultdict(list)
    for row in data["look"]:
        if type(row.get("opens_at")) is int:
            samples[row["opens_at"]].append(row)
    actions = [row for row in data["react"] if now - 6 * HOUR <= row.get("ts", 0) <= now and buy_targets(row)]
    supply = [row for row in events if row["kind"] == "supply" and now - 6 * HOUR <= row["ts"] < now
              and ours(row["data"])]
    balances = sorted(data["book"], key=lambda row: row["ts"])
    output = []
    for start, observed in sorted(samples.items()):
        if not now - 6 * HOUR <= start <= now:
            continue
        effective_end = next((row["effective_end"] for row in reversed(observed)
                              if type(row.get("effective_end")) is int and row["effective_end"] > start), None)
        end = next((row["closes_at"] for row in reversed(observed)
                    if type(row.get("closes_at")) is int and row["closes_at"] > start), effective_end)
        if end is None:
            continue
        stop = min(now, end)
        moves = [row for row in actions if start <= row["ts"] < stop]
        buys = [row["data"] for row in supply if start <= row["ts"] < stop]
        opening_cash = next((row for row in reversed(balances) if start - 1800 <= row["ts"] <= start), {})
        cash = opening_cash.get("balance")
        spend = sum(row.get("total") or 0 for row in buys) if coverage else None
        sleeping = sum(max(0, min(right, stop) - max(left, start)) for left, right in data["sleep_spans"])
        output.append(dict(opens_at=start, end=end, effective_end=effective_end, open_observed=any(row.get("opened") for row in observed),
                           elapsed_s=stop-start, sleep_s=sleeping, buy_calls=len(moves),
                           model_quote_requests=sum(len(buy_targets(row)) for row in moves),
                           model_quote_skus=len({sku for row in moves for sku in buy_targets(row)}),
                           purchased=sum(row.get("qty") or 0 for row in buys) if coverage else None,
                           spend=spend, balance_at=opening_cash.get("ts"), balance=cash,
                           balance_pct=round(100 * spend / cash, 3) if cash and spend is not None else None,
                           budget_pct=round(100 * spend / (.25 * cash), 2) if cash and spend is not None else None))
    return output


def demand_table(events, demand, stock, catalog, quotes, rejections, policy, now):
    purchases, sales, asks = Counter(), Counter(), Counter()
    prices = defaultdict(list)
    names = {}
    incomplete, unique_asks = 0, set()
    for event in events:
        if not now - DAY <= event["ts"] < now:
            continue
        data, kind = event["data"], event["kind"]
        sku = data.get("sku")
        if kind == "settle":
            if not sku:
                incomplete += 1
                continue
            sales[sku] += 1
            value = finite_amount(data)
            if value is not None:
                prices[sku].append(value)
        elif kind == "supply" and sku:
            purchases[sku] += data.get("qty") or 0
        if sku and data.get("name"):
            names[sku] = data["name"]
    for row in demand:
        stamp = row.get("ts", 0)
        if not now - DAY <= stamp < now:
            continue
        for sku, count in (row.get("q") or {}).items():
            key = row.get("from"), sku, int(stamp // 600)
            if count == 0 and key not in unique_asks:
                asks[sku] += 1
                unique_asks.add(key)
    holding = Counter(row["sku"] for row in stock if row.get("sku"))
    products = {row["sku"]: row for row in catalog if row.get("sku")}
    recent = {}
    for row in quotes:
        for sku, item in row.get("items", {}).items():
            if sku not in recent or recent[sku]["ts"] <= row["ts"]:
                recent[sku] = dict(item, ts=row["ts"])
    costs = defaultdict(list)
    for row in rejections:
        for item in row.get("units", ()):
            if type(item.get("cost")) in (float, int):
                costs[row["sku"]].append(dict(item, ts=row["ts"]))
    for row in stock:
        if row.get("sku") and type(row.get("cost")) in (float, int):
            costs[row["sku"]].append(dict(grade=row.get("grade"), cost=row["cost"],
                                          ts=row.get("supplied_at") or 0, held=True))
    skus = set(asks) | set(sales) | set(purchases) | set(holding) | set(recent)
    table = []
    values = policy.get("values", policy)
    for sku in sorted(skus, key=lambda sku: (-asks[sku], -sales[sku], -purchases[sku], sku)):
        product = products.get(sku, {})
        quote = recent.get(sku)
        cost_row = max(costs[sku], key=lambda row: row["ts"], default={})
        cost = cost_row.get("cost")
        floor = floor_kind = None
        if cost is not None and product.get("kind") == "food":
            multiplier = Decimal(str(values.get("food_floor_multiple", 1.03)))
            add = Decimal(str(values.get("food_floor_add", 300)))
            floor = ceil((Decimal(str(cost)) * multiplier + add) / 10) * 10
            floor_kind = "식품 일반 하한"
        elif cost is not None and product.get("kind") == "goods":
            floor = ceil((cost + 210) / .99 / 10) * 10
            floor_kind = "공산품 손익분기"
        table.append(dict(sku=sku, name=names.get(sku) or product.get("name") or sku,
                          market_bought=purchases[sku], market_sales=sales[sku], own_unfilled=asks[sku],
                          median=median(prices[sku]) if prices[sku] else None, price_n=len(prices[sku]),
                          held=holding[sku], quote=quote, cost=cost, cost_basis="보유 원가" if cost_row.get("held") else "견적 원가",
                          grade=cost_row.get("grade"), cost_at=cost_row.get("ts") or None,
                          floor=floor, floor_kind=floor_kind, floor_margin=round(net_sale(floor) - cost, 2) if floor is not None else None))
    return table, incomplete


def diagnose(snapshot, now):
    if not snapshot.get("coverage") or now - snapshot.get("as_of", 0) > 1800:
        return {"flag": False, "reason": "recent complete ledger required"}
    own = snapshot["goal"]["own"]
    lagging = [peer for peer in [*snapshot["goal"]["peers"], *snapshot["goal"].get("throughput_peers", [])] if peer["sales"] > own["sales"]
               and peer["bought"] > own["bought"] and peer["breadth"] > own["breadth"]]
    known = [row for row in snapshot["windows"] if row["end"] <= now]
    slept = [row for row in known if row["sleep_s"]]
    calls = [row for row in known if row["model_quote_requests"]]
    narrow = len(calls) >= 3 and median([row["model_quote_skus"] for row in calls]) <= 1
    duration = (known[-1]["opens_at"] - known[0]["opens_at"]) if known else 0
    flag = bool(lagging and duration >= 2 * HOUR and (len(slept) >= 3 or narrow))
    return dict(flag=flag, duration_s=duration, windows=len(known), sleep_windows=len(slept),
                request_windows=len(calls), median_requested_skus=median([row["model_quote_skus"] for row in calls]) if calls else None,
                own={key: own[key] for key in ("name", "sales", "bought", "breadth")},
                peers=[{key: row[key] for key in ("name", "rank", "sales", "bought", "breadth")} for row in lagging])


def observed_own_by_grade(comparison,market_shares,ledger,now):
    # Keep the public price and sales population unchanged. Resolve our own count separately.
    unresolved=sum(1 for e in ledger if e["kind"]=="settle" and now-DAY<=e["ts"]<now
                   and ours(e["data"]) and not (e["data"].get("sku") and e["data"].get("grade")))
    comparison["own_unresolved_24h"]=unresolved
    for row in market_shares:
        cell=comparison["prices"][row["sku"]][row["grade"]]
        cell["ours_24h"]=row["own_units"]


def collect(root, now, events):
    data = metrics.load(root)
    agent = root / "agent"
    ledger = sorted({event["seq"]: event for event in events}.values(), key=lambda row: row["seq"])
    coverage = bool(ledger and min(row["ts"] for row in ledger) <= now - DAY)
    comparison = public_comparisons.survey(ledger, now)
    comparison["coverage_72h"] = bool(ledger and min(row["ts"] for row in ledger) <= now - 3*DAY)
    ledger = hydrate_rows(ledger, agent)
    rank_dir = root.parent / "r4-rank"
    board = latest(rank_dir / "board.jsonl")
    shops = latest(rank_dir / "shops.jsonl")
    balance = latest(rank_dir / "balances.jsonl")
    balances = balance["data"] if balance and abs(balance["ts"] - board.get("ts", 0)) <= 60 else {}
    previous_at = balance.get("ts", now) - DAY
    recent_balances = assortment.recent_rows(rank_dir / "balances.jsonl", previous_at - 1800) if balances else ()
    prior = next((row for row in recent_balances if row["ts"] <= previous_at), {})
    prior_balances = prior.get("data", {})
    units = assortment.grades_and_units(assortment.read(agent / "data/book_state.json", {}))
    catalog = assortment.read(agent / "data/catalog.json", [])
    policy = assortment.read(agent / "data/policy.json", {})
    prices = assortment.read(agent / "data/prices.json", {})
    market_shares = public_comparisons.share_rows(comparison, ledger, units, prices, policy, now)
    observed_own_by_grade(comparison,market_shares,ledger,now)
    recent = lambda name, start: list(assortment.recent_rows(agent / name, start))
    quotes = recent("data/standing_buy/evidence.jsonl", now - DAY)
    rejections = recent("data/standing_buy/quote_rejections.jsonl", now - DAY)
    demand, sealed = demand_table(ledger, data["demand"], units, catalog, quotes, rejections, policy, now)
    book = recent("data/book.jsonl", now - 3 * DAY)
    look = assortment.read(agent / "data/look.json", {})
    rice = next((row["cover_full_market_h"] for row in market_shares if row["sku"]=="G08f8a849" and row["grade"]=="B"),None)
    here = next_tools.state(now,next_tools.windows(data["look"]),look.get("stock_unpriced",0),
                            any(row.get("own_unfilled") for row in demand),rice)
    releases=assortment.read(root/"meta/deploys.json",[])
    cutover = next((row["restarted_at"] for version in ("v1.162", "v1.158")
                    for row in reversed(releases)
                    if row["version"] == version and row["status"] in ("watch", "kept")
                    and row.get("restarted_at")), now)
    evidence=next_tools.compile_experience(data,ledger,book,now,policy,cutover,here)
    goal = throughput(ledger, board.get("data", {}).get("shops", []),
                      shops.get("data", {}).get("shops", []), balances, now, coverage, prior_balances)
    current_book = max((row for row in data["book"] if now-1800 <= row["ts"] <= now),
                       key=lambda row:row["ts"],default={})
    own = goal["own"]
    own["chain_wallet"] = own["wallet"]
    own["wallet"] = current_book.get("balance")
    own["wallet_book_at"] = current_book.get("ts")
    talk = recent("logs/talk.jsonl", now - DAY)
    unmet = missed_demand.build(
        data["demand"], talk, ledger, assortment.read(agent/"data/customer_book.json", {}),
        units, prices, catalog, comparison, own["wallet"], now)
    unmatched=desk_observation.requests(talk,catalog,comparison,ledger,now)
    unmet["constraint_misses"] = unmatched
    checkout_receipts=desk_observation.checkouts(recent("data/demand.jsonl",now-3*DAY),ledger,now,
                                               max((event["ts"] for event in ledger),default=0))
    diagnostics=unmet.pop("diagnostic_events", [])
    posts = missed_demand.forum_records(root, now - DAY, now)
    posting = missed_demand.posting_stats(posts, data["demand"], ledger, now)
    unmet["experience"]=missed_demand.experience(diagnostics,data["demand"],posts,ledger,
                                                assortment.read(agent/"data/customer_book.json",{}),now)
    evidence["demand_and_regulars"]=unmet["experience"]
    reserved = assortment.read(agent/"data/reserved.json", {})
    desk = dict(policy, **assortment.read(agent/"data/standing_buy/desk_policy.json", {}))
    changed = {step["args"]["sku"] for step in data["react"] if now-3600 <= step.get("ts",0) <= now
               and next_tools.value_action(step)=="price" and next_tools.result_text(step).startswith("OK")}
    forum_state=assortment.read(agent/"data/forum.json",{})
    recent={key for key,stamp in forum_state.get("recent_bodies",{}).items()
            if type(stamp) in (int,float) and now-3600<stamp<=now}
    drafts = missed_demand.offer_drafts(unmet, changed, units, prices, reserved, comparison, desk, now,recent)
    flow = sellthrough.build(ledger, book, units, prices, comparison, policy, desk,
                             assortment.read(agent/"data/customer_book.json",{}), now, covered=coverage)
    if coverage:
        flow["rice_price_experience"] = sellthrough.rice_price_performance(data["react"], ledger, now-DAY, now)
    price_rankings.attach(flow,data["react"],ledger,book,units,now)
    rotation = turnover(ledger, book, units, now)
    indexed = {row["sku"]: row for row in rotation}
    for sku,row in flow["held"].items():
        entry = indexed.get(sku)
        if entry is None:
            entry = dict(sku=sku, n=0, sold=0, held=0, expired=0, unresolved=0, sold_hours=None,
                         sold_hours_n=0, held_hours=None, realized_margin=None, realized_margin_n=0, units=[])
            rotation.append(entry)
        entry["sellthrough"] = row

    return dict(as_of=now, board_at=board.get("ts"), balance_at=balance.get("ts") if balances else None, prior_balance_at=prior.get("ts"),
                coverage=coverage, ledger_head=ledger[-1]["seq"] if ledger else None, ledger_sale_sku_missing=sealed,
                goal=goal,
                demand=demand, turnover=rotation, sellthrough=flow,
                missed_demand=unmet, posting=posting, post_drafts=drafts,
                market_shares=market_shares, comparison=comparison, next_tools=evidence,
                checkout_receipts=checkout_receipts,
                windows=supply_resources(data, ledger, now, coverage))


def refresh(root, now=None):
    now = int(time.time()) if now is None else now
    target = root / "agent" / OBSERVATION
    locked = root / "meta/agent/cache/market_observations.lock"
    locked.parent.mkdir(parents=True, exist_ok=True)
    with locked.open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if target.is_file() and now - target.stat().st_mtime < 300:
            return
        snapshot = collect(root, now, scorecard.sync(now))
        comparison_target = root / "agent" / public_comparisons.FILE
        comparison_next = comparison_target.with_suffix(".next")
        comparison_next.write_text(json.dumps(snapshot.pop("comparison"), ensure_ascii=False), encoding="utf-8")
        comparison_next.replace(comparison_target)
        evidence_target = root / "agent" / next_tools.FILE
        evidence_next = evidence_target.with_suffix(".next")
        evidence_next.write_text(json.dumps(snapshot.pop("next_tools"), ensure_ascii=False), encoding="utf-8")
        evidence_next.replace(evidence_target)
        temporary = target.with_suffix(".next")
        temporary.write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
        temporary.replace(target)

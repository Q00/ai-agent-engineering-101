"""Observe which next actions led to a trade, using visible history and the ledger."""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
import re

from harness import metrics
from item_economics import net_sale
from market_metrics import finite_amount, ours

FILE = "data/next_tools.json"
DAY = 86400
VALUES = ("buy", "price", "forum")
OBSERVERS = ("customers", "stats")
HOUR = 3600
STATE_LINE = re.compile(r"다음 도구 후보\((창 [^)]+)\)\s*·\s*([a-z]+)")


def result_text(step):
    return str(metrics.observation(step) or "")


def value_action(row):
    action = row.get("action")
    args = row.get("args") or {}
    if action == "buy" and args.get("mode") not in {"preview", "cancel"} and not args.get("dry_run"):
        return action
    if (action == "price" and args.get("sku") and args.get("grade") in {"A","B","C"}
            and type(args.get("credits")) is int and "가격 변경 없음" not in result_text(row)):
        return action
    if action == "forum" and args.get("mode") in {"reply","post"}:
        return action
    return None


def supply_state(stamp, windows):
    for start, end in reversed(windows):
        if start <= stamp < end:
            return "창 열림" if stamp < end-15 else "창 마감"
        if start <= stamp:
            break
    return "창 닫힘"


def state(stamp, windows, unpriced, missing, rice):
    stock = "미가격" if unpriced else "품절 문의" if missing else "쌀 시장 4h↓" if rice is not None and rice < 4 else "기타 재고"
    return supply_state(stamp, windows) + "·" + stock


def windows(rows):
    stops = {r["opens_at"]:r["closes_at"] for r in rows
             if type(r.get("opens_at")) is int and type(r.get("closes_at")) is int}
    return sorted(stops.items())


def outcomes(steps, ledger, book, now, policy, demand=()):
    sells = defaultdict(list)
    slots = defaultdict(list)
    by_unit = {}
    costs = {}
    inquiry = defaultdict(list)
    policy = policy.get("thresholds",policy)
    for row in demand:
        for sku in (row.get("q") or {}):
            inquiry[sku].append(row["ts"])
    for sample in book:
        for kind in ("bought","sold","expired"):
            for unit in sample.get(kind,[]):
                if unit.get("unit") and isinstance(unit.get("cost"),(int,float)):
                    costs[unit["unit"]] = (unit["cost"],unit.get("kind"))
    for row in ledger:
        data = row["data"]
        if not ours(data): continue
        if row["kind"] == "settle":
            key = data.get("sku"),data.get("grade")
            sells[key].append((row["ts"],data))
            if data.get("unit"):
                by_unit[data["unit"]]=(row["ts"],data)
        elif row["kind"] == "supply":
            slots[data.get("sku")].append((row["ts"],data.get("units") or []))
    for key in sells:
        sells[key].sort(key=lambda pair:pair[0])
    result = {}
    last_buy = 0
    latest_price = {}
    for index in reversed(range(len(steps))):
        step=steps[index]
        if value_action(step) == "price" and result_text(step).startswith("OK"):
            args=step["args"]
            key=(args.get("sku"),args.get("grade"))
            latest_price[index]=latest_price.get(key,now+1)
            latest_price[key]=step["ts"]
    for index, step in enumerate(steps):
        action=value_action(step)
        args=step.get("args") or {}
        text=result_text(step)
        stamp=step["ts"]
        if action == "buy":
            match=re.search(r"매입 확정 (\d+)개",text)
            filled=int(match[1]) if match else 0
            if "예약으로 저장" in text:
                continue  # A saved order belongs to the later execution, not this direct call.
            units=[]
            for item in args.get("items") or []:
                if not isinstance(item,dict): continue
                units += [(at,u) for at,ids in slots.get(item.get("sku"),[]) if max(last_buy,stamp-100) < at <= stamp+2 for u in ids]
            units = list(dict.fromkeys(units)) if len(units)==filled else []
            matured=[(at,u) for at,u in units if at <= now-DAY]
            sold=[(u,by_unit[u][1]) for at,u in matured if u in by_unit and at <= by_unit[u][0] <= at+DAY]
            margin=[net_sale(amount)-costs[u][0] for u,data in sold
                    if u in costs and (amount:=finite_amount(data)) is not None]
            result[index]=dict(ok=filled>0,units=filled,bought_observed=len(matured),sold_24h=len(sold),margins=margin)
            last_buy=max(last_buy,stamp)
        elif action == "price":
            if not text.startswith("OK"):
                result[index]=dict(ok=False)
                continue
            key=args["sku"],args["grade"]
            cutoff=min(stamp+6*HOUR,latest_price.get(index,now+1))
            observed=[sale for ts,sale in sells.get(key,[]) if stamp < ts <= cutoff]
            provable,unknown = [],False
            for sale in observed:
                amount=finite_amount(sale)
                base=costs.get(sale.get("unit"))
                if amount is None or not base:
                    unknown=True
                    continue
                cost,kind=base
                floor=(cost+210)/.99 if kind=="goods" else cost*policy.get("food_floor_multiple",1.03)+policy.get("food_floor_add",300)
                provable.append(amount>=floor)
            if any(provable) or cutoff <= now and not unknown:
                result[index]=dict(ok=any(provable))
        elif action == "forum":
            if args["mode"]=="reply":
                result[index]=dict(ok=text.startswith("OK") and bool(re.search(r"답글 ID \d+|답글 게시 확인",text)))
            elif not text.startswith("OK") or "게시 1건" not in text:
                result[index]=dict(ok=False)
            elif stamp+HOUR<=now:
                skus=set(re.findall(r"G[0-9a-fA-F]{8}",str(args.get("text",""))))
                if skus:
                    cited=[ts for (sku,_),rows in sells.items() if sku in skus for ts,_ in rows]
                    after=sum(stamp<ts<=stamp+HOUR for ts in cited)
                    before=sum(stamp-HOUR<ts<=stamp for ts in cited)
                    asked=[ts for sku in skus for ts in inquiry.get(sku,())]
                    before_asks=sum(stamp-HOUR<ts<=stamp for ts in asked)
                    after_asks=sum(stamp<ts<=stamp+HOUR for ts in asked)
                    result[index]=dict(ok=after>before or after_asks>before_asks,post_before=before,post_after=after,
                                       inquiries_before=before_asks,inquiries_after=after_asks)
    return result


def current_choices(index, source, current, aggregate=None):
    local = index.get(current, {}).get(source) or index.get(current, {}).get("*") or {}
    aggregate = aggregate or {}
    names=VALUES+OBSERVERS
    rows=[]
    for name in names:
        data=local.get(name,{})
        overall=aggregate.get(name,{})
        fallback=data.get("n",0)<5 and overall.get("n",0)>data.get("n",0)
        if fallback:
            data=overall
        n=data.get("n",0)
        success=data.get("success",0)
        units=data.get("units",0)
        value=units/n if name=="buy" and n else success/n if n else 0
        words=f"시도 적음 n={n}" if n<5 else f"성공 {100*success/n:.0f}% n={n}"
        if fallback:
            words+=" 전체"
        if name=="buy" and n:
            words+=f", 평균 {units/n:.1f}개"
            if data.get("matured"):
                words+=f", 24h 판매 {100*data['sold']/data['matured']:.0f}%"
            if data.get("margin_n"):
                words+=f", 순마진 {data['margin_total']/data['margin_n']:,.0f}"
        rows.append((value,n,name,words))
    if not any(row[1]>=5 for row in rows):
        return []
    return [f"{name} {words}" for _,_,name,words in sorted(rows,key=lambda row:(row[1]<5,-row[0],-row[1],names.index(row[2])))]


TRANSITION_PERIOD = 3 * HOUR
MIN_OUTCOME_SAMPLES = 5
# Observation tools are useful as candidates too, even if the next step fails.
CANDIDATES = VALUES + OBSERVERS + ("look", "note")


def candidate_action(row):
    action = row.get("action")
    if action == "buy":
        return action if value_action(row) else None
    if action == "price":
        args = row.get("args") or {}
        if args.get("sku") and args.get("credits") is not None and "가격 변경 없음" in result_text(row):
            return None
    return action if action in CANDIDATES else None


def transition_outcomes(steps, ledger, book, now):
    # Separately retain raw execution success as reference. A shop action's
    # measured result is the shop's subsequent outcome, not an attribution.
    result = defaultdict(lambda: defaultdict(Counter))
    end_at = {}
    marks = sorted((r for r in book if type(r.get("units")) is int
                    and isinstance(r.get("balance"), (int, float)) and r["ts"] <= now),
                   key=lambda row: row["ts"])
    times = [r["ts"] for r in marks]
    sales = sorted(e["ts"] for e in ledger if e["kind"] == "settle" and ours(e["data"]))
    ledger_start = min((e["ts"] for e in ledger), default=now)
    ledger_end = min(now, max((e["ts"] for e in ledger), default=0))

    def prior(stamp):
        pos = bisect_right(times, stamp) - 1
        if pos >= 0 and stamp - times[pos] <= 1200:
            return marks[pos]
        return None

    for previous, step in zip(steps, steps[1:]):
        source, action = previous.get("action"), candidate_action(step)
        at = step["ts"]
        if not source or action is None or at - previous["ts"] > 900:
            continue
        totals = result[source][action]
        totals["calls"] += 1
        observation = metrics.observation(step)
        totals["ok"] += observation is not None and not metrics.failure(observation)
        end = at + TRANSITION_PERIOD
        if at < ledger_start or end > ledger_end or at < end_at.get((source, action), 0):
            continue
        opening, closing = prior(at), prior(end)
        if opening is None or closing is None:
            continue
        count = bisect_left(sales, end) - bisect_left(sales, at)
        average_stock = (opening["units"] + closing["units"]) / 2
        totals["n"] += 1
        totals["sales"] += count
        totals["cash"] += closing["balance"] - opening["balance"]
        if average_stock > 0:
            totals["turn_n"] += 1
            totals["turn"] += count / average_stock
        end_at[source, action] = end
    return {s: dict(actions) for s, actions in result.items()}


def rank_transitions(transitions):
    output = {}
    for source, candidates in transitions.items():
        rows = []
        for action, count in candidates.items():
            n = count["n"]
            rows.append(dict(tool=action, n=n,
                             sales=count["sales"] / n if n else None,
                             cash=count["cash"] / n if n else None,
                             turnover=count["turn"] / count["turn_n"] if count["turn_n"] else None,
                             calls=count["calls"], success=count["ok"]))
        measured = [r for r in rows if r["n"] >= MIN_OUTCOME_SAMPLES]
        # Equal rank weight for all three outcomes without mixing units.
        # Break ties with cash, then sales, then names for a reproducible order.
        for row in measured:
            row["rank_points"] = sum(
                other[field] is not None and (row[field] is None or other[field] > row[field])
                for field in ("cash", "sales", "turnover") for other in measured)
        measured.sort(key=lambda r: (r["rank_points"], -r["cash"], -r["sales"], r["tool"]))
        sparse = sorted((r for r in rows if r["n"] < MIN_OUTCOME_SAMPLES), key=lambda r: (-r["n"], r["tool"]))
        output[source] = measured + sparse
    return output


def compile_experience(data, ledger, book, now, policy, cutover, current):
    steps=sorted((row for row in data["react"] if now-3*DAY<=row.get("ts",0)<=now),
                 key=lambda row:row["ts"])
    assessed=outcomes(steps,ledger,book,now,policy,data.get("demand",()))
    help_outcomes={}
    for index,step in enumerate(steps[:-1]):
        if step.get("action") not in OBSERVERS or steps[index+1]["ts"]-step["ts"]>900:
            continue
        successor=steps[index+1]
        action=value_action(successor)
        if action is None:
            help_outcomes[index]={"ok":False}
        elif index+1 in assessed and (action!="buy" or successor["ts"]>=cutover):
            help_outcomes[index]={"ok":assessed[index+1]["ok"]}
    opens=windows(data["look"])
    unpriced,missing,rice=False,False,None
    table=defaultdict(lambda:defaultdict(lambda:defaultdict(Counter)))
    direct=Counter()
    helpful=defaultdict(Counter)
    aggregate=defaultdict(Counter)
    historical=Counter()
    for idx, step in enumerate(steps[:-1]):
        action=step.get("action")
        text=result_text(step)
        if action=="look":
            unpriced="미가격 재고" in text.split("\n",1)[0]
            missing="품절 문의" in text
            cover=re.search(r"G08f8a849 B [^\n]+?· ([\d.]+)h",text)
            rice=float(cover[1]) if cover else None
        after=steps[idx+1]
        value=value_action(after)
        item=assessed.get(idx+1)
        if not value and idx+1 in help_outcomes:
            value,item=after["action"],help_outcomes[idx+1]
        key=STATE_LINE.search(text)
        current_state=key[1] if key else state(step["ts"],opens,unpriced,missing,rice)
        if item is None or not value or after["ts"]-step["ts"]>900:
            continue
        if value=="buy" and after["ts"]<cutover:
            historical[value]+=1
            continue
        if action in {"look","customers","stats"} and value in VALUES:
            helpful[action]["n"] += 1
            helpful[action]["success"] += item["ok"]
        buckets=[table[current_state][source][value] for source in (str(action or ""), "*")]
        buckets.append(aggregate[value])
        for counts in buckets:
            counts["n"]+=1
            counts["success"]+=item["ok"]
            counts["units"]+=item.get("units",0)
            counts["matured"]+=item.get("bought_observed",0)
            counts["sold"]+=item.get("sold_24h",0)
            if item.get("margins"):
                counts["margin_n"]+=len(item["margins"])
                counts["margin_total"]+=sum(item["margins"])
        direct[value]+=1
    rendered={key:{source:current_choices(table,source,key,aggregate) for source in values}
              for key,values in table.items()}
    return dict(as_of=now,cutover=cutover,current=current,history_before_fix=dict(historical),
                global_choices=current_choices({}, "*", current,aggregate),
                totals=dict(direct),states=dict(table),choices=rendered,helpful=dict(helpful),
                aggregate=dict(aggregate),
                outcome_choices=rank_transitions(transition_outcomes(steps, ledger, book, now)))

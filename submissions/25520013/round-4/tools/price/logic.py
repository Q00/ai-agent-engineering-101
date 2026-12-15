import time
import json
from pathlib import Path
"""Native tool composition shared by the short action entry points."""
import re
import runpy

TOOL_NAME = 'price'


def _call(name, args, kit):
    run_tool = runpy.run_path(f"toolsrc/{name}/logic.py")["run"]
    return getattr(run_tool, "native", run_tool)(args, kit)


def _supply_context(text):
    source = Path("toolsrc/look/logic.py")
    if source.is_file():
        return runpy.run_path(str(source))["append_supply"](text, source="price", limit=1250 if "단계 검토" in text else 600)
    marker = "공급 시각 자료 없음"
    return text[:599 - len(marker)] + "\n" + marker


def _reply(*facts, error=None, details=None):
    head = "OK" if not error else f"FAIL: {' '.join(str(error).split())[:180]}"
    summary = "\n".join(dict.fromkeys(facts)) or "확인된 변화 0건"
    pointer = f"\n상세 {details}" if details else ""
    return _supply_context(f"{head}\n{summary}{pointer}")


def market_differences():
    def read(name):
        try:
            return json.loads(Path(f"data/{name}.json").read_text())
        except (OSError, ValueError):
            return {}

    trend = read("market_comparisons").get("prices", {}) or read("trend").get("prices", {})
    prices = read("prices")
    units = read("book_state").get("units", {})
    gaps = {}
    for uid, unit in units.items():
        sku, grade = unit.get("sku"), unit.get("grade")
        median = trend.get(sku, {}).get(grade, {}).get("median")
        ours = prices.get(uid, {}).get("price")
        if sku and grade and isinstance(median, (int, float)) and isinstance(ours, (int, float)):
            delta = round(ours - median)
            old = gaps.get((sku, grade), 0)
            if abs(delta) > abs(old):
                gaps[sku, grade] = delta
    sides = []
    for title, sign in (("시장가보다 낮음", -1), ("시장가보다 높음", 1)):
        records = sorted(((diff * sign, sku, grade, diff) for (sku, grade), diff in gaps.items()
                          if diff * sign > 0), reverse=True)
        if records:
            sides.append(f"{title} " + ", ".join(f"{sku} {grade} {diff:+,}크레딧"
                                                 for _, sku, grade, diff in records[:3]))
    return sides or ["비교할 SKU·등급 시세 차 없음"]


def desk_settings(args):
    import json
    import os
    import tempfile

    path = Path("data/standing_buy/desk_policy.json")
    try:
        previous = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        previous = {}
    updates = {key: args[key] for key in ("regular_discount", "desk_pick_order", "desk_offer_limit")
               if key in args}
    if not updates:
        return _reply(f"현재 설정 {previous or '기본 할인 0.03, 등급 우선, 3개'}", details=str(path))
    discount = updates.get("regular_discount", .03)
    limit = updates.get("desk_offer_limit", 3)
    order = updates.get("desk_pick_order", "grade")
    if (type(discount) not in (int, float) or not 0 <= discount <= .10
            or type(limit) is not int or not 1 <= limit <= 3
            or order not in ("grade", "price", "expiry")):
        return _reply(error="regular_discount 0~0.1, desk_offer_limit 1~3, desk_pick_order grade/price/expiry")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        json.dump(dict(previous, **updates), stream)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(stream.name, path)
    return _reply("응대 설정 " + ", ".join(f"{key}={value}" for key, value in updates.items()), details=str(path))


def staged_food(view,ready,prices,now,sku=None,grade=None):
    import math
    from datetime import datetime
    if not view["CLEARANCE_AT"]<=now<view["ROUND_END"]:
        return []
    market=view["read"]("data/market_comparisons.json",{})
    fresh=0<=now-market.get("as_of",0)<=1800
    history=list(view["rows"]("data/standing_buy/price_choices.jsonl",262144))
    lower=view["price_clearance_floor"]()
    if lower is None:return []
    values=view["read"]("data/policy.json",{}).get("thresholds",{})
    lines=[]
    for s,g,name in (("G02f9f99c","C","총각김치"),("G00b8acf0","B","생수"),("G159be1f8","C","취나물")):
        if (sku and sku!=s) or (grade and grade!=g):
            continue
        units=[u for u in ready if u["sku"]==s and u["grade"]==g and u.get("kind")=="food" and view["valid_price"](prices.get(u["unit"]))]
        tag=f"{name} {g} {len(units)}개"
        if not units:
            lines.append(tag+" · 판매 가능 재고 없음")
            continue
        ref=market.get("prices",{}).get(s,{}).get(g,{}) if fresh else {}
        median=ref.get("median")
        if not median or not ref.get("n"):
            lines.append(tag+" · 동급 중앙값 갱신 필요, 조정 보류")
            continue
        costs=[prices[u["unit"]]["price"] for u in units]
        low=max(lower(u,"food",values,now) or 0 for u in units)
        tag+=f" 현재 {min(costs)}~{max(costs)} 등급공통 하한 {low} · 동급 {ref.get('hours','?')}h 중앙 {median:g}({ref['n']}건)"
        stamp=max((r["ts"] for r in history if view["CLEARANCE_AT"]<=r.get("ts",0)<=now and r.get("sku")==s and r.get("grade")==g and r.get("status")=="applied"),default=0)
        if stamp and now<stamp+7200:
            lines.append(tag+" · "+datetime.fromtimestamp(stamp+7200,tz=view["KST"]).strftime("%H:%M")+" 문의·정산 재평가")
            continue
        choice=None
        for u in sorted(units,key=lambda u:(u.get("expires_at") or view["ROUND_END"],u["unit"])):
            current=prices[u["unit"]]["price"]
            floor=lower(u,"food",values,now)
            if not floor or current<=median or current<=floor+10:continue
            target=max(floor+10,math.ceil(current*.8/10)*10,math.floor(median/10)*10)
            if target<current:
                choice=f"1개 {current}→{target} · 선택 1개 하한 {floor} → price "+json.dumps(dict(sku=s,grade=g,unit=u["unit"],credits=target),separators=(",",":"))
                break
        lines.append(tag+" · "+(choice or "현 가격 유지 검토"))
    return (["단계 검토 · 일부 1개 먼저, 적용 2시간 뒤 문의·정산 재평가"]+lines) if lines else []


def closing_prices(view, units, now):
    if not view["CLEARANCE_AT"] <= now < view["ROUND_END"]:
        return []
    read = view["read"]
    ready = view["sellable_units"](units, read("data/reserved.json", {}), now)
    _, rows = view["closing_observation"](units, ready, read("data/prices.json", {}),
                                           read("data/policy.json", {}).get("thresholds", {}), {}, now)
    candidates = [r for r in rows if (r["max_list_price"] or 0) > r["group_floor"]]
    count = sum(r["units"] for r in rows)
    return [f"재고 {len(units)}개 · 판매 가능 식품 {count}개 · 처분 후보 {len(candidates)}종(등급별) · 가격 변경 0건",
            *staged_food(view,ready,read("data/prices.json",{}),now),
            *(view["closing_disposal_line"](r, now) for r in candidates[:3])]


def choices_for(args, units=None):
    path=Path("toolsrc/look/logic.py")
    if not path.is_file():
        return []
    view=runpy.run_path(str(path))
    return view["current_price_choices"](args, units=units or [])



def synchronized_stock(synchronized):
    if type(synchronized.get("units")) is not int:
        return None
    try:
        units = json.loads(Path("data/stock.json").read_text())["units"]
    except (OSError, ValueError, KeyError):
        return None
    return units if isinstance(units, list) and len(units) == synchronized["units"] else None


def available_units(units):
    source = Path("toolsrc/look/logic.py")
    if not source.is_file():
        return None
    view = runpy.run_path(str(source))
    return view["sellable_units"](units, view["read"]("data/reserved.json", {}), time.time())


def stock_recovery(sku, grade, units):
    held = {}
    for item in units:
        if item["sku"] == sku:
            held[item["grade"]] = held.get(item["grade"], 0) + 1
    counts = " / ".join(f"{letter} {held[letter]}개" for letter in sorted(held)) or "0개"
    return [f"{sku} {grade} 0개 · 미판매·미예약 보유 {counts}", *choices_for({"sku": sku}, units)[:1]]


def unchanged_listing(sku, grade, credits, synchronized):
    if type(synchronized.get("units")) is not int:
        return 0
    try:
        inventory=json.loads(Path("data/stock.json").read_text())
        prices=json.loads(Path("data/prices.json").read_text())
    except (OSError,ValueError):
        return 0
    units=inventory.get("units",[])
    if len(units)!=synchronized["units"]:
        return 0
    same = [unit for unit in units if unit.get("sku") == sku and unit.get("grade") == grade]
    if not all((row := prices.get(unit["unit"]) or {}).get("price") == credits
               and row.get("rule") != "temporary_floor" for unit in same):
        return 0
    if goods := [unit for unit in same if unit.get("kind") == "goods"]:
        rules = runpy.run_path("toolsrc/price_rule/logic.py")
        thresholds = rules["read_thresholds"]({})
        now = time.time()
        trial_floor = rules["trial_floor_lookup"](now)
        if any(credits < rules["goods_unit_floor"](unit, thresholds, now, trial_floor(unit)) for unit in goods):
            return 0
    return len(same)


def matching_listing(units, sku, grade):
    try:
        prices = json.loads(Path("data/prices.json").read_text())
    except (OSError, ValueError):
        return {}
    return {unit["unit"]: prices.get(unit["unit"]) or {} for unit in units or ()
            if unit.get("sku") == sku and unit.get("grade") == grade}


def existing_price_counts(before, after):
    stable = {uid: row["price"] for uid, row in before.items()
              if type(row.get("price")) is int and row["price"] > 0 and row.get("rule") != "temporary_floor"}
    changed = sum(after.get(uid, {}).get("price") != value for uid, value in stable.items())
    return len(stable), changed, len(before) - len(stable)


def price_options_for(sku, grade):
    source=Path("toolsrc/look/logic.py")
    if not source.is_file():
        return {},[],None
    views=runpy.run_path(str(source))
    helpers=(views.get("price_rank_options"),views.get("price_rank_line"))
    if not all(helpers):
        return {},[],None
    snapshot=views["market_snapshot"]()
    stamp=snapshot.get("as_of")
    if type(stamp) not in (int,float) or not 0<=time.time()-stamp<=1800:
        return {},[],helpers[1]
    group,options=helpers[0](snapshot,sku,grade)
    return group,options,helpers[1]


def ranking_feedback(sku, grade, requested, group, options, render, *, status, applied=None):
    rank=next((row["rank"] for row in options if row["price"]==requested and row["available"] and row["n"]),None)
    log=dict(ts=time.time(),sku=sku,grade=grade,requested=requested,rank=rank,status=status,applied=applied,
             options=[{field:row[field] for field in ("price","rank","n","hours","revenue_per_hour","profit_per_hour")}
                      for row in options if row["available"]])
    try:
        with Path("data/standing_buy/price_choices.jsonl").open("a",encoding="utf-8") as stream:
            stream.write(json.dumps(log,ensure_ascii=False)+"\n")
    except OSError:
        pass
    if not options or render is None:
        if not applied:
            return []
        current=f"{applied[0]:,}" if applied[0]==applied[1] else f"{applied[0]:,}~{applied[1]:,}"
        try:
            comparisons=json.loads(Path("data/market_comparisons.json").read_text()).get("prices",{})
        except (OSError,ValueError):
            comparisons={}
        median=comparisons.get(sku,{}).get(grade,{}).get("median")
        reference=f" · 공개 중앙값 {median:,.0f}" if isinstance(median,(int,float)) else ""
        return [f"{sku} {grade} 현재 {current}{reference} · 시간당 결과 미집계·표본 적음"]
    best = next((row for row in options if row.get("rank") and row["available"] and row["n"]), None)
    selected = next((row for row in options if row["price"] == requested and row["available"]), None)
    if best is None:
        sample = selected or next((row for row in options if not row["n"]), None)
        return [render(sku, grade, sample, exact=False)] if sample is not None else []
    label=(f"선택 {rank}위" if rank else "목록 밖 선택")
    already=(applied==[best["price"],best["price"]] or
             status=="error" and "현재" in best["tags"] and group.get("priced")==group.get("n"))
    first = render(sku, grade, best, already=already)
    if selected is not None and not selected["n"]:
        return [first, render(sku, grade, selected, exact=False)]
    return [first, label]


def _request(args, kit):
    # The model can choose these values. Fixtures and original tool flags are
    # accepted only in runner tests through the injected test callable.
    if TOOL_NAME == "buy":
        items = args.get("items")
        if not isinstance(items, list) or not 1 <= len(items) <= 12:
            return _reply(error='items에 매입할 sku와 qty를 1~12종 넣을 수 있습니다.')
        if any(not isinstance(row, dict) or type(row.get("qty")) is not int or
               not 1 <= row["qty"] <= 12 or not isinstance(row.get("sku"), str) or
               not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", row["sku"]) for row in items):
            return _reply(error="각 품목의 sku와 수량 1~12개 확인")
        selected = {row["sku"]: row["qty"] for row in items}
        if len(selected) != len(items):
            return _reply(error="같은 SKU를 한 항목으로 합칠 수 있습니다.")
        result = _call("restock", {"selected": selected}, kit)
        if result.get("open") is False:
            return _reply(error="공급 창 닫힘", details="data/restock.json")
        log = result.get("log", [])
        bought = sum(row.get("bought", 0) for row in log
                     if type(row.get("code")) is int and 200 <= row["code"] < 300)
        paid = sum(row.get("paid", 0) for row in log)
        errors = [row.get("skip") or f"HTTP {row.get('code', '?')}" for row in log
                  if row.get("skip") or not (type(row.get("code")) is int and 200 <= row["code"] < 300)]
        if not log:
            errors = ["적격 매입 견적 없음"]
        if bought:
            _call("inventory_sync", {}, kit)
        return _reply(f"매입 확정 {bought}개, 결제 {paid:,}크레딧",
                      error=" / ".join(dict.fromkeys(errors)) if errors else None,
                      details="data/restock.json")
    if TOOL_NAME == "price":
        if args.get("mode")=="sale":
            if args.get("publish") is True:return sale_drafts()
            return sale_request(args,kit)
        if args.get("mode") == "desk":
            return desk_settings(args)
        if args.get("mode") == "trend":
            result = _call("market_trend", {}, kit)
            compared = market_differences()
            return _reply(f"시세 관찰 {result.get('sku_count',0)}종 · 가격 변경 0건",
                          *compared,details="data/market_comparisons.json")
        sku, grade, price = (args.get(k) for k in ("sku", "grade", "credits"))
        resolver=Path("toolsrc/buy/logic.py")
        if sku is not None and resolver.is_file():
            sku,reason=runpy.run_path(str(resolver))["resolve_sku"](sku)
            if reason:
                return _reply(error=reason)
            args=dict(args,sku=sku)
        if price is None:
            units = synchronized_stock(_call("inventory_sync", {}, kit))
            if units is None:
                return _reply(error="실재고 확인 실패")
            options=choices_for(args, units)
            if sku and Path("toolsrc/look/logic.py").is_file():
                view=runpy.run_path("toolsrc/look/logic.py")
                now=time.time()
                stage=staged_food(view,view["sellable_units"](units,view["read"]("data/reserved.json",{}),now),
                                  view["read"]("data/prices.json",{}),now,sku,grade)
                if stage:
                    return _reply(*stage,details="data/look.json")
            if not sku and not grade and Path("toolsrc/look/logic.py").is_file():
                closing = closing_prices(runpy.run_path("toolsrc/look/logic.py"), units, time.time())
                if closing:
                    return _reply(*closing, *options[:3], details="data/look.json")
            return _reply(*(options[:3] or ["이 품목에서 확인된 미가격·임시 재고 없음" if not sku
                                           else "요청한 품목·등급 재고 없음"]), details="data/look.json")
        if not (isinstance(sku, str) and grade in ("A", "B", "C")
                and type(price) is int and 1 <= price <= 20_000_000):
            return _reply(error="가격 입력은 SKU·A/B/C·1~20,000,000 정수입니다.")
        synchronized = _call("inventory_sync", {}, kit)
        units = synchronized_stock(synchronized)
        live = available_units(units) if units is not None else None
        if live is not None and not any(item["sku"] == sku and item["grade"] == grade for item in live):
            return _reply(*stock_recovery(sku, grade, live), error="해당 품목·등급의 실재고가 없습니다")
        if "unit" in args:
            unit=args["unit"]
            if not isinstance(unit,str) or not live:
                return _reply(error="단위별 실재고 확인 필요")
            view=runpy.run_path("toolsrc/look/logic.py")
            if not view["CLEARANCE_AT"]<=time.time()<view["ROUND_END"] or not any(
                    u["unit"]==unit and u["sku"]==sku and u["grade"]==grade and u.get("kind")=="food" for u in live):
                return _reply(error="정오 이후 판매 가능 식품 단위·품목·등급만 선택 가능")
            result=_call("price_rule",{"requested":dict(sku=sku,grade=grade,unit=unit,credits=price)},kit)
            if result.get("error"):
                return _reply(error=result["error"])
            if result.get("units")!=1:
                return _reply(error="변경 단위 수 확인 필요")
            ranking_feedback(sku,grade,price,None,[],None,status="applied",applied=[result["min"],result["max"]])
            return _reply(f"{sku} {grade} 1개 {unit} 가격 {result['min']:,} · 2시간 뒤 문의·정산 재평가")
        group,options,formatter=price_options_for(sku,grade)
        if already := unchanged_listing(sku,grade,price,synchronized):
            ranked=ranking_feedback(sku,grade,price,group,options,formatter,status="unchanged",applied=[price,price])
            return _reply(f"{sku} {grade} {already}개가 이미 {price:,}크레딧 · 가격 변경 없음",
                          *ranked, *choices_for({}, units)[:1], details="data/prices.json")
        before = matching_listing(units, sku, grade)
        result = _call("price_rule", {"requested": {"sku": sku, "grade": grade, "credits": price}}, kit)
        if result.get("error"):
            ranked=ranking_feedback(sku,grade,price,group,options,formatter,status="error")
            recovery = stock_recovery(sku, grade, live) if live is not None and "실재고" in result["error"] else []
            return _reply(*recovery, *ranked, error=result["error"])
        stable, changed, registered = existing_price_counts(before, matching_listing(units, sku, grade))
        status = "unchanged" if stable and not changed else "applied"
        ranked=ranking_feedback(sku, grade, price, group, options, formatter, status=status,
                                applied=[result["min"], result["max"]])
        source=Path("toolsrc/look/logic.py")
        draft=[]
        if source.is_file():
            proposer=runpy.run_path(str(source)).get("post_draft_from_sale")
            if proposer:
                draft=proposer(sku, grade, units or [])
        receipt = f"{sku} {grade} {result['units']}개 가격 {result['min']:,}~{result['max']:,}크레딧"
        if status == "unchanged":
            receipt = f"{sku} {grade} 기존 {stable}개 가격 변경 없음"
            if registered:
                receipt += f" · 신규·임시 {registered}개 가격 {result['min']:,}~{result['max']:,}크레딧 확정"
        cash_view=runpy.run_path(str(source)).get("settled_schedule") if source.is_file() else None
        recovery=cash_view(sku,grade,units or [],time.time()) if cash_view else []
        return _reply(receipt, *recovery, *ranked, *draft, details="data/prices.json")
    if TOOL_NAME == "customers":
        mode = args.get("mode", "demand")
        paths = {"demand": ("demand_map", "data/asks.json"),
                 "history": ("customer_book", "data/customer_book.json"),
                 "regular": ("regular_model", "data/regular_demand.json")}
        if mode not in paths:
            return _reply(error="mode는 demand, history, regular 중 하나입니다.")
        name, path = paths[mode]
        result = _call(name, {}, kit)
        facts = []
        if mode == "demand":
            count = result.get("asks", {})
            missed = result.get("miss", {})
            facts = [f"문의 {len(count)}품목", "품절 문의 " + ", ".join(
                f"{s} {m['6h']}건" for s, m in sorted(missed.items(), key=lambda x: -x[1]["6h"])[:5])]
        else:
            facts = [f"손님 기록 {len(result.get('buyers', {}))}건"]
            if result.get("summary"):
                facts = [str(result["summary"])[:160]]
        return _reply(*facts, error=result.get("error"), details=path)
    if TOOL_NAME == "forum":
        mode = args.get("mode", "read")
        if mode == "read":
            result = _call("forum_watch", {}, kit)
            items = [f"{row.get('id')}번 {str(row.get('text') or row.get('body') or '')[:125]}"
                     for row in result.get("new", [])[:2] if isinstance(row, dict)]
            return _reply(f"관련 새 글 {len(result.get('new', []))}건", *items,
                          error=result.get("error"), details="data/forum_mentions.json")
        if mode == "reply":
            post, reply = args.get("id"), args.get("text")
            if type(post) is not int or post <= 0 or not isinstance(reply, str) or not 1 <= len(reply) <= 300:
                return _reply(error="확인한 글 id와 300자 이내 text가 필요합니다.")
            result = _call("forum_watch", {"done": [{"id": post, "reply": reply}]}, kit)
            return _reply(f"답글 처리 {post}번", error=result.get("error") or result.get("errors"),
                          details="data/forum_mentions.json")
        if mode == "post":
            result = _call("forum_post", {}, kit)
            post = result.get("post")
            return _reply(f"게시 {1 if post else 0}건" + (f", ID {post}" if post else ""),
                          error=result.get("skipped") or (f"HTTP {result.get('status')}" if not post else None),
                          details="data/forum.json")
        if mode == "card":
            _call("inventory_sync", {}, kit)
            _call("card_writer", {}, kit)
            return _reply("가게 카드 1건 갱신", details="card.json")
        return _reply(error="mode는 read, reply, post, card 중 하나입니다.")
    text = args.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > 400:
        return _reply(error="남길 판단 메모를 400자 이내로 적으세요.")
    with open("notes.md", "a", encoding="utf-8") as stream:
        stream.write(" ".join(text.split()) + "\n")
    return _reply("판단 메모 1건 기록", details="notes.md")


def _standing_dispatch(kit):
    module_path = Path("../meta/agent/harness/standing_buy.py")
    if module_path.is_file():
        try:
            standing = runpy.run_path(str(module_path))
            start = time.time()
            standing["record_start"]("tool", stamp=start)
            return standing["execute"](kit, deadline=start + 145)
        except (OSError, ValueError) as exc:
            return f"예약 조회 {type(exc).__name__}"
    return None


def _standing_result(value, receipt):
    if not receipt:
        return value
    body = value.rsplit("\n", 1)[0]
    return _supply_context(body + "\n예약 집행 " + receipt)


def run(args, kit):
    receipt = _standing_dispatch(kit)
    return _standing_result(_request(args, kit), receipt)

def sale_target(cost):
    if type(cost) is not int or cost<=0:raise ValueError("원가 확인 필요")
    return ((103*cost+999)//1000)*10+300


def sale_targets(units,prices):
    return [(u,prices[u["unit"]]["price"],min(prices[u["unit"]]["price"],sale_target(u["cost"]))) for u in units]


def sale_request(args,kit):
    if not 1797252960<=time.time()<1797260340:return "FAIL: 폐업 정리 기간 밖"
    units=synchronized_stock(_call("inventory_sync",{},kit))
    if units is None:return "FAIL: 실재고 동기화 필요"
    ready=available_units(units)
    if ready is None:return "FAIL: 판매 가능 재고 확인 필요"
    prices=json.loads(Path("data/prices.json").read_text())
    targets=sale_targets(ready,prices)
    changes=[(u,p,v) for u,p,v in targets if p!=v]
    if args.get("apply") is not True:
        examples=[f"{u['sku']}/{u['grade']} {p}→{v}" for u,p,v in changes[:8]]
        return "\n".join(["OK",f"폐업 정리 세일 23:59까지 · 잔여가치 0 · 현가와 개별 원가×1.03+300 올림 중 낮은 값 · {len(changes)}/{len(targets)}개 조정 대상",*examples,
                          '전체 적용 → price {"mode":"sale","apply":true}'])
    applied=0
    for u,p,v in changes:
        if time.time()>=1797260340:break
        reserved=json.loads(Path("data/reserved.json").read_text())
        if reserved.get(u["unit"],{}).get("until",0)>time.time():continue
        if json.loads(Path("data/prices.json").read_text()).get(u["unit"],{}).get("price")!=p:continue
        request=dict(sku=u["sku"],grade=u["grade"],unit=u["unit"],credits=v)
        receipt=_call("price_rule",dict(requested=request),kit)
        if receipt.get("units")!=1 or receipt.get("min")!=v or receipt.get("max")!=v:
            return f"FAIL: {applied}개 적용 뒤 {u['sku']} 확인 필요"
        applied+=1
    actual=json.loads(Path("data/prices.json").read_text())
    verified=sum(actual.get(u["unit"],{}).get("price")==v for u,p,v in targets)
    return "\n".join(["OK" if verified==len(targets) else "FAIL: 예약·가격 재확인",
        f"폐업 정리 세일 · {applied}개 변경 · 현가 이하 세일가 일치 {verified}/{len(targets)}개 · 예약 등 제외 {len(units)-len(ready)}개",
        '다음 → price {"mode":"sale","publish":true} 로 카드·포럼 판매가 문안 조회'])


def sale_drafts():
    units=available_units(json.loads(Path("data/stock.json").read_text())["units"])
    prices=json.loads(Path("data/prices.json").read_text())
    chosen={}
    for u,p,v in sale_targets(units,prices):
        if not p or p!=v:continue
        key=u["sku"],u["grade"]
        if key not in chosen or p<chosen[key][0]:chosen[key]=(p,u)
    products=[];lines=["폐업 정리 세일 · 오늘 밤 23:59까지"]
    for (s,g),(p,u) in sorted(chosen.items(),key=lambda item:(item[0][0] not in ("G08cbcee7","G65142db1","Gab7c8b3d","G010b96aa","G00c60e91","G00b8acf0"),item[1][0])):
        if len(products)>=12:break
        products.append(dict(sku=s,grade=g,credits=p))
        name=u["name"].replace("상등급","").strip()
        line=f"{name} ({s}) · 인증 {g}등급 · {p:,}크레딧"
        if len("\n".join(lines+[line]))<=590:lines.append(line)
    if not products:return "OK\n판매 가능 상품 없음"
    card=dict(mode="card",intro="폐업 정리 세일 · 오늘 밤 23:59까지. 상품별 가격은 아래 진열 목록에서 확인해 주세요.",products=products)
    post=dict(mode="post",text="\n".join(lines))
    return "\n".join(["OK","카드·포럼 문안 조회만 · 게시 전 실재고 재검증",*["forum "+json.dumps(x,ensure_ascii=False,separators=(",",":")) for x in (card,post)]])

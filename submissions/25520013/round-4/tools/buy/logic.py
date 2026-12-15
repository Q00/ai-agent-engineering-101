"""Native tool composition shared by the short action entry points."""
import json
import math
import re
import time
from collections import Counter
from datetime import datetime

import httpx
from pathlib import Path
import runpy

TOOL_NAME = 'buy'
SCHEDULE_STANDING = True
# The sole live calendar and allow-list are in look. Without that tool fail closed.
_schedule_path=Path("toolsrc/look/logic.py")
_calendar=runpy.run_path(str(_schedule_path)) if _schedule_path.is_file() else {}
PURCHASE_CUTOFF=_calendar.get("PURCHASE_CUTOFF",0)
REOPEN_START=_calendar.get("REOPEN_START",0)
REOPEN_END=_calendar.get("REOPEN_END",0)
REOPEN_SKUS=frozenset(_calendar.get("REOPEN_SKUS",{}))
PURCHASE_CLOSED="라운드 일정 · 12-14 00:00 KST 원칙 중단 · 예외 시간 외 예약·시험 포함 매입 중단"


def purchase_deadline(now):
    return _calendar["purchase_until"](now) if _calendar else PURCHASE_CUTOFF


def reopen_error(items,kit,now,*,view=None):
    if now<PURCHASE_CUTOFF:
        return None
    if not REOPEN_START<=now<REOPEN_END:
        return PURCHASE_CLOSED
    if not items or not isinstance(items,list):
        return "재개 품목의 SKU와 수량 필요"
    counts=Counter()
    try:
        for item in items:
            k=item["sku"]
            if not isinstance(k,str) or type(item["qty"]) is not int or item["qty"]<1:
                return "재개 대상과 양의 정수 수량만 허용"
            counts[k]+=item["qty"]
        if view is None:
            view=runpy.run_path("toolsrc/look/logic.py")
        stock=view["live_inventory_units"](kit)
        caps=view["reopen_limits"](time.time(),stock)
        grouped=Counter()
        for k,n in counts.items():
            if k not in caps:
                return "실재고·원장 확인 전 매입 중단" if k in REOPEN_SKUS else "오늘 미충족 요청 또는 추가 상한이 없는 품목"
            group=view.get("REQUEST_LABEL",{}).get(k,k)
            grouped[group]+=n
            n=grouped[group]
            if n>caps[k][3]:
                return f"{k} 요청 {n}개가 마감까지 추가 상한 {caps[k][3]}개 초과"
    except (OSError,KeyError,TypeError,ValueError,AttributeError,IndexError,httpx.HTTPError):
        return "실재고·원장 확인 실패로 매입 중단"
    return None


class PurchaseClosed(Exception):
    pass


class PurchaseWindow:
    """Delegate existing kit operations and deny payment at the closing boundary."""

    def __init__(self, kit, items=None):
        self.delegate = kit
        self.items = items

    def __getattr__(self, name):
        operation = getattr(self.delegate, name)
        if name != "pay":
            return operation

        def before_cutoff(*args, **kwargs):
            if reopen_error(self.items,self.delegate,time.time()) or time.time()>=purchase_deadline(time.time()):
                raise PurchaseClosed
            return operation(*args, **kwargs)

        return before_cutoff


def _call(name, args, kit):
    run_tool = runpy.run_path(f"toolsrc/{name}/logic.py")["run"]
    return getattr(run_tool, "native", run_tool)(args, kit)


def _supply_context(text):
    source = Path("toolsrc/look/logic.py")
    if "매입 확정 " in text or "미리보기 · 결제 0건" in text:
        footer = runpy.run_path(str(source))["supply_footer"]() if source.is_file() else "공급 시각 자료 없음"
        keep = []
        for line in dict.fromkeys(text.splitlines()):
            if line != footer and len("\n".join([*keep,line,footer])) <= 790:
                keep.append(line)
        return "\n".join([*keep,footer])
    if source.is_file():
        limit = 1400 if "최근 3h 판매" in text or "보류 재호출 " in text else 600
        return runpy.run_path(str(source))["append_supply"](text, source="buy", limit=limit)
    marker = "공급 시각 자료 없음"
    return text[:599 - len(marker)] + "\n" + marker


def _reply(*facts, error=None, details=None):
    head = "OK" if not error else f"FAIL: {' '.join(str(error).split())[:180]}"
    lines = list(dict.fromkeys(fact for fact in facts if fact)) or ["확인된 변화 0건"]
    cover = [line for line in lines if "최근 3h 판매" in line or line.startswith("최근 3h 품목·등급 미확인")]
    costs = [line for line in lines if line.startswith(("매입분 잔고 ", "견적 결제 시 잔고 "))]
    priority = [line for line in cover if line.startswith(("재고 시간 초과 또는 무판매", "재고 확인 "))]
    if (cover or costs) and "매입 확정 " not in lines[0] and "미리보기 · 결제 0건" not in lines[0]:
        lines = [*priority, *costs, lines[0], *[line for line in cover if line not in priority],
                 *[line for line in lines[1:] if line not in cover and line not in costs]]
    pointer = [f"상세 {details}"] if details else []
    if details == "data/standing_buy/buy_market_quote.jsonl" and "매입 확정 " not in lines[0]:
        position = len(cover) + len(costs) + 1
        return _supply_context("\n".join([head, *lines[:position], *pointer, *lines[position:]]))
    return _supply_context("\n".join([head,*lines,*pointer]))


def _standing_module():
    return runpy.run_path("../meta/agent/harness/standing_buy.py")


def assortment_signals():
    source = Path("../meta/agent/harness/assortment.py")
    return runpy.run_path(str(source)) if source.is_file() else None


def stock_projection(result, selected):
    lines = []
    for sku, value in result.get("requested_stock", {}).items():
        qty, held, grade = selected[sku], value["held"], value.get("grade")
        grade_label = f" {grade}등급" if grade else ""
        hours = value.get("held_hours")
        after = value.get("after_hours")
        holding = f" = 약 {hours:g}시간분" if hours is not None else " · 판매 속도 미확인"
        projected = f" = 약 {after:g}시간분" if after is not None else ""
        lines.append(f"{sku}{grade_label} 보유 {held}개{holding} · 요청 {qty}개 매입 시 {held+qty}개{projected}")
    return lines


def cached_projection(items, assortment, now):
    if not assortment or "purchase_projection" not in assortment:
        return []
    projection = assortment["purchase_projection"](Path("."), now, items)
    return stock_projection({"requested_stock": projection}, {row["sku"]: row["qty"] for row in items})


def sellthrough_snapshot():
    try:
        snapshot = json.loads(Path("data/market_observations.json").read_text())
    except (OSError,ValueError):
        return {}
    stamp=snapshot.get("as_of")
    if not isinstance(stamp,(int,float)) or not 0 <= time.time()-stamp <= 1800:
        return {}
    return snapshot.get("sellthrough") or {}


def quote_market(quote, comparisons):
    by_grade=comparisons.get(quote["sku"],{})
    evidence=[]
    for unit in quote["comparison"]:
        grade,cost,floor=unit["grade"],unit["cost"],unit["floor"]
        entry=by_grade.get(grade) or {}
        low,p25=entry.get("low"),entry.get("p25")
        def profit(price):
            return round(.99 * price-210-cost,2) if price and isinstance(cost,(int,float)) else None

        evidence.append(dict(grade=grade, cost=cost, floor=floor, median=unit.get("market"),
                             p25=p25, low=low, profit_p25=profit(p25), profit_low=profit(low),
                             cheaper_possible=math.ceil(floor/10)*10 < low if low and floor else None,
                             low_n=entry.get("n",0),p25_n=entry.get("market_n",0)))
    return evidence


def save_quote_market(result, current, preview):
    quotes=result.get("quote_observations") or []
    if not quotes or not current:
        return
    try:
        path=Path("data/standing_buy/buy_market_quote.jsonl")
        with path.open("a",encoding="utf-8") as output:
            for quote in quotes:
                row=dict(ts=time.time(),sku=quote["sku"],preview=preview,eligible=quote["pass_checks"],
                         total_payment=quote["total_payment"],units=quote_market(quote,current.get("comparisons",{})))
                output.write(json.dumps(row,ensure_ascii=False)+"\n")
    except OSError:
        pass


def buy_stock_days(items,current):
    held=current.get("held") or {}
    if not held:
        return []
    facts=[]
    for item in items:
        sku=item["sku"]
        row=held.get(sku) or {}
        days=row.get("days")
        count=row.get("held",0)
        tail=f"{days:g}일" if days is not None else "24h 무판매" if count else ""
        facts.append(f"{sku} {count}개"+(f"/{tail}" if tail else ""))
    if not facts:
        return []
    return ["이미 보유 " + " · ".join(facts[:4])] + (["이미 보유 " + " · ".join(facts[4:])] if len(facts)>4 else [])



def demand_cache(view,units,now):
    try:
        ready=view["sellable_units"](units or [],view["read"]("data/reserved.json",{}),now)
        return view["learning_snapshot"](now,ready,view["read"]("data/prices.json",{})).get("forecast",{})
    except (KeyError,ValueError,TypeError,OSError,AttributeError):
        return {}


def supply_demand(cache,sku,grade,grades,counted,held,quotes,gap):
    if not cache or not gap or held is None:
        return None
    chosen={grade} if grade else {g for (s,g),n in counted.items() if s==sku and n and (not grades or g in grades)}
    if not chosen:
        chosen={u.get("grade") for q in quotes if q.get("sku")==sku for u in q.get("units",[]) if u.get("grade")}
    if not chosen:
        return None
    rows=[cache.get(sku+"/"+g,{}) for g in sorted(chosen)]
    if not all(row.get("basis2") and type(row.get("next20")) in (float,int) for row in rows):
        return None
    per_hour=sum(row["next20"] for row in rows)*3
    if per_hour<=0:
        return None
    return dict(rate=per_hour,expected=per_hour*gap/3600,grades="".join(sorted(chosen)),
                low=sum(row["low"] for row in rows),mid=sum(row["mid"] for row in rows),
                n=sum(row["basis2"]["sold72"] for row in rows),
                unmet=max(row["basis2"]["unmet6"] for row in rows))


def corrected_line(model,gap):
    return (f"{model['grades']} 공급 간격 약 {gap/60:.0f}분 보정 수요 {model['expected']:.2f}개"
            f" · 마감 하/중 {model['low']}/{model['mid']} · 재고72h 판매{model['n']} 미충족6h {model['unmet']}")


def buy_cover(items, result, units, now, kit=None, *, evidence=None):
    path = Path("toolsrc/look/logic.py")
    if not path.is_file():
        return []
    view = runpy.run_path(str(path))
    sale_evidence = view["recent_sales_counts"](now, kit=kit)
    sales, unresolved = sale_evidence if sale_evidence is not None else (None, {})
    counted = Counter((unit.get("sku"), unit.get("grade")) for unit in (units or ())
                      if (unit.get("expires_at") or now + 1) > now)
    stock = result.get("requested_stock", {})
    observations, priorities = [], []
    cache=demand_cache(view,units,now)
    gap = view["observed_supply_gap"](list(view["rows"]("data/look_windows.jsonl", 32768)), now)
    for item in items:
        sku, grade = item["sku"], item.get("grade")
        # Preview only. The quote inventory may already exclude a sale in the local book.
        snapshot=stock.get(sku) or {}
        if result.get("for_observation") and type(snapshot.get("held")) is int and units is not None:
            scope=snapshot.get("grade")
            recorded=sum(n for (code,g),n in counted.items() if code==sku and (not scope or g==scope))
            if recorded!=snapshot["held"]:
                label=scope or "전체 등급"
                observations.append(f"재고 확인 {sku} {label} 견적 시 보유 {snapshot['held']}개 · 저장값 불일치로 예약·재고 시간 미확인")
                continue
        # C stock cannot substitute for buyable A/B stock in non-rice food.
        food_ab = not grade and sku != "G08f8a849" and any(
            unit.get("sku") == sku and unit.get("kind") == "food" for unit in (units or ()))
        grades = (grade,) if grade else ("A", "B") if food_ab else ()
        quoted=tuple(sorted({u.get("grade") for q in result.get("quote_observations",[]) if q.get("sku")==sku
                             for u in q.get("units",[]) if u.get("grade")}))
        if quoted and units is not None and result.get("for_observation"):
            grades=quoted
            grade=quoted[0] if len(quoted)==1 else None
            food_ab=True
        label = f"{sku} {'/'.join(grades)}" if grades else sku
        if sku in stock and not food_ab:
            held = stock[sku]["held"]
        elif units is None:
            held = None
        else:
            held = (sum(counted[sku, letter] for letter in grades) if grades
                    else sum(n for (code, _), n in counted.items() if code == sku))
        sold = None if sales is None else sum(sales[sku, letter] for letter in grades) if grades else sales[sku]
        unknown = unresolved.get(None, 0) + (unresolved.get(sku, 0) if grades else 0)
        line = view["stock_cover_line"](label, held, sold, unknown)
        hours = view["stock_cover"](held, sold + unknown if sold is not None else None)
        expected = view["until_supply_stock"](held, sold, unknown, gap)
        model=supply_demand(cache,sku,grade,grades,{} if result.get("for_observation") and quoted else counted,held,result.get("quote_observations") or [],gap)
        if model:
            hours=held/model["rate"]
            expected=model["expected"]
        def supplied(u):
            cert=u.get("cert")
            data=cert.get("cert") if isinstance(cert,dict) else None
            return u.get("received_at") or u.get("supplied_at") or (data.get("supplied_at") if isinstance(data,dict) else None)
        ages=[now-stamp for u in (units or ()) if u.get("sku")==sku
              and (not grades or u.get("grade") in grades)
              and (u.get("expires_at") or now+1)>now
              for stamp in (supplied(u),) if type(stamp) in (int,float) and 0<stamp<=now]
        age_info={}
        if held and len(ages)==held:
            age_info={"age_min_s":int(min(ages)), "age_max_s":int(max(ages))}
            if max(ages)<10800:
                for event in reversed(list(view.get("rows",lambda *_:())("data/standing_buy/evidence.jsonl",131072))):
                    if not now-max(ages)-10<=event.get("ts",0)<=min(now,now-max(ages)+60):
                        continue
                    purchase=event.get("items",{}).get(sku) or {}
                    if purchase.get("bought") and (purchase.get("stock_cover") or {}).get("held")==0:
                        age_info["from_empty"]=True
                        break
        if evidence is not None:
            evidence[sku] = dict(**age_info,held=held, grade=grade, coverage_grades=grades, sold_3h=sold, unresolved_3h=unknown,
                                 supply_gap_s=gap, forecast=model,
                                 cover_lower_s=round(hours * 3600, 3)
                                 if hours is not None and math.isfinite(hours) else None)
        if held is not None and sold is not None:
            count = f"{sold}개 확인" + (f"·품목 미확인 최대 {unknown}개" if unknown else "")
            if hours is not None and math.isfinite(hours):
                cover = f"재고 약 {math.floor(hours * 10) / 10:g}시간치"
                if unknown:
                    cover += " 이상"
            else:
                cover = "소진 미관측"
            short = f"{label} 보유 {held}개 · {cover} · 최근 3h 판매 {count}"
            if held==0:
                short=f"{label} 보유 0개 · 품절 · 최근 3h 판매 {count}(수요 상한 아님)"
            elif model:
                short=f"{label} 보유 {held}개 · 재고 약 {hours:.2f}시간치 · 최근 3h 판매 {count}"
            if model:
                short+=" · "+corrected_line(model,gap)
            elif held==0:
                short+=" · 보정 자료 미갱신, 품절 중 수요 미확인"
            elif expected is not None:
                short += f" · 공급 간격 약 {round(gap/60)}분, 그동안 판매 예상 최대 {expected}개"
            excess = bool(held and ((sold==0 and unknown==0) or (expected is not None and held>expected)))
            if age_info and sold==0 and not unknown:
                short+=" · "+age_label(age_info)
            short+=view.get("reservation_note",lambda *_:"")(units,sku,now)
            line = short
            measured = hours is not None and math.isfinite(hours) and held > 0
            priorities.append((measured, excess, hours if hours is not None else 0, held, line))
        observations.append(line)
    if priorities:
        _, excess, _, _, short = max(priorities)
        observations.remove(short)
        prefix = "재고 시간 초과 또는 무판매 · " if excess else "재고 확인 "
        observations.insert(0, prefix + short)
    if unresolved:
        observations.append(f"최근 3h 품목·등급 미확인 정산 {sum(unresolved.values())}건 · 판매·재고 시간 범위에 반영")
    return observations


def cash_impact(spent, balance=None, *, preview=False):
    if not isinstance(spent, (int, float)) or spent <= 0:
        return ""
    prefix = "견적 결제 시 잔고 " if preview else "매입분 잔고 "
    after = f" · 동기화 잔고 {balance:,}크레딧" if isinstance(balance, (int, float)) else ""
    return f"{prefix}-{spent:,}크레딧{after}"


def quote_prices(quote, comparisons=None):
    def credits(value):
        return f"{value:,.0f}" if isinstance(value, (int, float)) else "미확인"

    def allocated(row):
        return row.get("allocated_lot_payment",row.get("quote_payment_per_unit",row.get("cost")))
    cash_gaps = []
    for item in quote["comparison"]:
        cost, market, paid = item.get("cost"), item.get("market"), allocated(item)
        if all(type(n) in (int,float) for n in (cost,market,paid)) and cost != paid and market > 0:
            net = market*.99-210
            cash_gaps.append(f"{item.get('grade')} 상품마진 {net-cost:+,.0f}·배분 결제 {paid:,.0f}·현금 회수차 {net-paid:+,.0f}")
    gap = " · "+cash_gaps[0] if cash_gaps else ""
    units = Counter(
        f"{row.get('grade')} 원가 {credits(row.get('cost'))}·결제 "
        f"{credits(allocated(row))}·"
        f"비교 {credits(row.get('market'))}·하한 {credits(row.get('floor'))}·"
        f"마진 {credits(row.get('market_margin_after_payment', row.get('market_margin')))}"
        for row in quote["comparison"]
    )
    amount = " / ".join(f"{unit} ×{count}" if count > 1 else unit for unit, count in units.items())
    reasons = " / ".join(quote.get("reasons") or ())
    reasons = {
        "goods C cost cap": "C 공산품 원가 20,000 이상",
        "time budget": "결제 확인 시간 부족",
        "25%": "잔고 대비 25% 초과",
    }.get(reasons, reasons)
    spend = quote.get("balance_pct")
    if isinstance(spend, (int, float)) and spend > 25:
        reasons += f" · 잔고 {spend:g}% > 25%"
    verdict = "검사 통과" if quote.get("pass_checks", not reasons) else f"거절 {reasons}"
    if comparisons:
        facts=[]
        for row in quote_market(quote,comparisons):
            def signed(value):
                return f"{value:+,.0f}" if type(value) in (float,int) else "?"
            low=f"최저 {credits(row['low'])}({signed(row['profit_low'])})"
            p25=f"p25 {credits(row['p25'])}({signed(row['profit_p25'])})"
            room="·최저가 미만 불가" if row["cheaper_possible"] is False else ""
            facts.append(f"{row['grade']} 원가/하한 {credits(row['cost'])}/{credits(row['floor'])} · {low}·{p25}{room}")
        facts=list(dict.fromkeys(facts))
        short=("통과" if quote.get("pass_checks") else f"거절 {reasons.split(' / ',1)[0][:38]}")
        more=f" · 외 {len(facts)-2}유형" if len(facts)>2 else ""
        return f"견적 {quote['sku']} {sum(units.values())}개 {short} · " + " / ".join(facts[:2]) + more + gap
    return f"{quote['sku']} {sum(units.values())}개 · {verdict} · {amount}" + gap


def merge_buy_observation(answer, demand):
    lines=answer.splitlines()
    prefixes=("견적 ","이미 보유 ","재고 시간 초과 또는 무판매","최근 3h 품목·등급 미확인","상세 data/standing_buy/buy_market_quote.jsonl",
              "요청 ","매입분 잔고 ","견적 결제 시 잔고 ","재고 확인 ")
    important=[row for row in lines[2:] if row.startswith(prefixes) or "최근 3h 판매" in row]
    other=[row for row in lines[2:] if row not in important]
    return _supply_context("\n".join([*lines[:2],*important,*demand,*other]))


def recheck_line(item, *, planned=False):
    import json
    item={k:item[k] for k in ("sku","grade","qty") if item.get(k) is not None}
    args=json.dumps({"mode":"reserve" if planned else "preview","items":[item]},separators=(",",":"))
    return ("다음 창 재확인 " if planned else "무결제 조건 확인 ") + "buy " + args


def preview_next(summary, approved):
    # Keep the evidence and executable call together even on multi-item quotes.
    tail = ("현재 견적 통과 · buy "+json.dumps({"items":approved},separators=(",",":"))
            if approved else "공급·재고 변동 확인 → look {}")
    if len(tail)>600:
        tail="공급 상세 → inspect_supply {}"
    lines=[line for line in summary.splitlines() if not line.startswith("다음 도구 후보(")]
    def priority(line):
        if line=="OK" or line.startswith("FAIL:"):
            return 0
        if line.startswith(("미리보기","같은 미납","견적별 ")) or "개추정" in line or "개견적" in line:
            return 1
        if "보정 수요" in line or "품절 중 수요 미확인" in line:
            return 2
        if "거절" in line or "통과" in line or "동일 견적" in line:
            return 2
        return 3
    body=[]
    budget=min(1300,790+sum(len(line)+1 for line in lines if line.startswith("견적별 "))+sum(line.startswith("같은 미납") for line in lines)*100)
    for line in sorted(lines,key=priority):
        if len("\n".join([*body,line,tail]))<=budget:
            body.append(line)
    return "\n".join([*body,tail])


CONFIRMATION = Path("data/standing_buy/confirmation.json")
CONFIRMATION_LOG = CONFIRMATION.with_name("buy_confirmation.jsonl")


def confirmation_state():
    try:
        return json.loads(CONFIRMATION.read_text())
    except FileNotFoundError:
        return {}


def save_confirmation(state):
    CONFIRMATION.parent.mkdir(parents=True, exist_ok=True)
    temporary = CONFIRMATION.with_suffix(".next")
    temporary.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    temporary.replace(CONFIRMATION)


def confirmation_log(event, item, **facts):
    CONFIRMATION_LOG.parent.mkdir(parents=True, exist_ok=True)
    with CONFIRMATION_LOG.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(dict(ts=time.time(), event=event, sku=item["sku"], qty=item["qty"],
                                     grade=item.get("grade"), **facts), ensure_ascii=False) + "\n")


def age_label(facts):
    oldest=facts.get("age_max_s")
    if oldest is None:
        return "보유시간 미확인"
    age=lambda x: f"{x}초" if x<60 else f"{x//60}분"
    span=age(oldest) if oldest==facts["age_min_s"] else age(facts["age_min_s"])+"~"+age(oldest)
    prefix="품절 후 입고" if facts.get("from_empty") else "입고 후"
    return f"{prefix} {span}" + (" · 3h 미만 보유" if oldest<10800 else "")


def hold_reason(facts):
    oldest=facts.get("age_max_s")
    zero=facts.get("sold_3h")==0 and facts.get("unresolved_3h")==0
    span=min(oldest,10800) if oldest is not None else None
    return dict(zero=zero,observed_s=span if zero else None)


def requires_confirmation(facts):
    gap, duration = facts.get("supply_gap_s"), facts.get("cover_lower_s")
    return bool(facts.get("held") and (
        hold_reason(facts)["zero"]
        or (gap is not None and duration is not None and duration > gap)))


def hold_fact(item, facts, units, public):
    sku, grade = item["sku"], item.get("grade")
    costs = [u["cost"] for u in units if u.get("sku") == sku and (grade is None or u.get("grade") == grade)
             and type(u.get("cost")) in (int, float) and 0 < u["cost"] < float("inf")]
    cost = (public.get("supply_costs", {}).get(sku) or {}).get("median")
    if not isinstance(cost, (int, float)) or not 0 < cost < float("inf"):
        cost = sum(costs) / len(costs) if costs else None
    debit = f"예상 잔고 −{round(cost * item['qty']):,}크레딧" if cost else "잔고 감소액은 견적 때 확인"
    seconds, gap = facts["cover_lower_s"], facts["supply_gap_s"]
    cover = f"{seconds/3600:.1f}시간치" if seconds is not None else "소진 미관측"
    if seconds is not None and facts["unresolved_3h"] and not facts.get("forecast"):
        cover += " 이상"
    gap_text = f"{gap/60:.0f}분" if gap is not None else "미확인"
    if facts.get("forecast"):
        gap_text=corrected_line(facts["forecast"],gap).replace("공급 간격 약 ","")
    if hold_reason(facts)["zero"]:
        gap_text+=" · 현재 보유분 관측 중 판매 0"
    grades = facts.get("coverage_grades") or ((grade,) if grade else ())
    label = f"{sku} {'/'.join(grades)}" if grades else sku
    return (f"매입 보류 {label} {item['qty']}개 · 보유 {facts['held']}개 · 최근 3h 판매 {facts['sold_3h']}개 · "
            f"재고 {cover} · 공급 간격 {gap_text} · {debit}")


def confirmation_gate(items, kit, reason, *, reserve=False, repeat=False, standing=False, confirmation=None):
    path = Path("toolsrc/look/logic.py")
    if not path.is_file():
        return items, []
    view = runpy.run_path(str(path))
    units = view["live_inventory_units"](kit)
    evidence = {}
    buy_cover(items, {}, units, time.time(), kit, evidence=evidence)
    state = confirmation_state()
    reason = " ".join(reason.split()) if isinstance(reason, str) else ""
    ready, held, notices = [], [], []
    mark = str(time.time_ns())
    channel = "standing" if standing else "reserve" if reserve else "direct"
    dirty = False
    for item in items:
        sku = item["sku"]
        plain = {key: item.get(key) for key in ("sku", "qty", "grade")}
        known = state.get(sku)
        if confirmation is not None and (not known or known["id"] != confirmation
                                          or known["item"] != plain or not reason):
            raise ValueError("보류 식별자 또는 이유가 유효하지 않습니다")
        approved = item.get("confirmed_reason") if standing else None
        if not approved and reason and known and known["item"] == plain:
            approved = reason
        facts = evidence.get(sku, {})
        if requires_confirmation(facts) and not approved:
            state[sku] = {"id": mark, "item": plain, "reserve": reserve, "repeat": repeat}
            held.append((plain, facts))
            dirty = True
            continue
        ready.append(dict(plain, confirmed_reason=approved) if approved else plain)
        if known and known["item"] == plain:
            state.pop(sku, None)
            dirty = True
    if dirty:
        save_confirmation(state)
    for item, facts in held:
        confirmation_log("held", item, channel=channel, confirmation=mark, stock_cover=facts)
    for item in ready:
        if item.get("confirmed_reason") and not standing:
            confirmation_log("reason", item, channel=channel, request=mark, reason=item["confirmed_reason"])
    if held:
        public = view["read"]("data/market_comparisons.json", {})
        notices = [hold_fact(item, facts, units, public) for item, facts in held]
        for i,(request,_) in enumerate(held):
            last=next((r for r in reversed(list(view.get("rows",lambda *_:())("data/standing_buy/quote_observations.jsonl",65536)))
                       if r.get("sku")==request["sku"] and r.get("quantity")==request["qty"] and r.get("preview") and r.get("pass_checks")
                       and 0<=time.time()-r["ts"]<120 and time.time()<(r.get("window") or 0)+180),None)
            if last:
                grades="".join(sorted({v["grade"] for v in last["comparison"]}))
                notices[i]=notices[i].rsplit(" · ",1)[0]+f" · 직전 견적 {grades} {last['total_payment']:,}원"
        item,f=held[0]
        span=hold_reason(f)["observed_s"]
        zero=("판매 0" if span is None else f"최근 {span//60}분 판매 0" if span>=60 else f"최근 {span}초 판매 0") if hold_reason(f)["zero"] else f"3h 판매 {f['sold_3h']}"
        gap=f.get("supply_gap_s")
        duration=f.get("cover_lower_s")
        cover=f" · 재고 {duration/60:.1f}분>간격 {gap/60:.1f}분" if gap and duration and duration>gap else ""
        reason=""
        forecast=f.get("forecast") or {}
        population=f" · 보유등급 {forecast['grades']} 마감 {forecast['low']}/{forecast['mid']}" if forecast else ""
        retry=json.dumps({"confirmation":mark,"reason":reason},ensure_ascii=False,separators=(",",":"))
        option="해당 근거 선택 시" if reason else "실제 이유 입력 후"
        availability=view.get("reservation_note",lambda *_:"")(units,item["sku"],time.time())
        notices.insert(0, f"{item['sku']} 보유 {f['held']}개{availability} · {age_label(f)} · {zero}{cover}{population} · 대기 또는 보류 재호출({len(held)}종, {option}) buy "+retry)
    return ready, notices


def with_confirmation(answer, notices, items=()):
    if not notices and not any(item.get("confirmed_reason") for item in items):
        return answer
    lines = answer.splitlines()
    reasons = [f"재호출 이유 {item['sku']} · {item['confirmed_reason'][:100]}"
               for item in items if item.get("confirmed_reason")]
    return _supply_context("\n".join([*lines[:1], *notices, *lines[1:2], *reasons, *lines[2:]]))


def reserve_with_confirmation(items, same_as_last, kit, reason, repeat, confirmation):
    blocked=reopen_error(items,kit,time.time())
    if blocked:
        return _reply(error=blocked)
    notices, confirmed = [], []
    counts = {"held":0, "ready":0}
    def prepare(valid):
        ready, rows = confirmation_gate(valid, kit, reason, reserve=True, repeat=repeat,
                                        confirmation=confirmation)
        counts["ready"] = sum(r["qty"] for r in ready)
        counts["held"] = sum(r["qty"] for r in valid) - counts["ready"]
        notices.extend(rows)
        confirmed.extend(row for row in ready if row.get("confirmed_reason"))
        return ready
    try:
        order, error = _standing_module()["reserve"](items, same_as_last, kit, repeat=repeat, prepare=prepare)
    except (OSError, ValueError, httpx.HTTPError) as exc:
        return _reply(error=f"예약 확인 {type(exc).__name__}")
    body = with_confirmation(_reply(f"다음 창 예약으로 저장: {order}" if order else "예약 추가 0개",
                                    error=error), notices, confirmed if order else [])
    head, _, rest = body.partition("\n")
    held = counts["held"]
    ready = counts["ready"]
    return (f"{head} · 매입 확정 0개 · 보류 {held}개 · 거절 {0 if order else ready}개 · 예약 {ready if order else 0}개\n" + rest)


def confirmation_stats():
    path = Path("toolsrc/look/logic.py")
    if not path.is_file():
        return _reply("최근 보류·재호출 자료 없음")
    read_rows = runpy.run_path(str(path))["rows"]
    recent = [row for row in read_rows(CONFIRMATION_LOG, 262144)
              if row.get("ts", 0) >= time.time() - 10800]
    kinds = Counter(row["event"] for row in recent)
    sample = next((row["reason"][:100] for row in reversed(recent) if row["event"] == "reason"), None)
    filled = sum(row["bought"] for row in recent if row["event"] == "result")
    return _reply(f"최근 3h 품목 보류 {kinds['held']}회 · 이유 제출 {kinds['reason']}회 · 정산 {filled}개",
                  *([f"최근 이유 {sample}"] if sample else []), details=str(CONFIRMATION_LOG))


def confirmed_price_calls(grades):
    source = Path("toolsrc/look/logic.py")
    options = []
    if source.is_file():
        try:
            view = runpy.run_path(str(source))
            for sku, counts in grades.items():
                for grade in counts:
                    for row in view["current_price_choices"]({"sku":sku,"grade":grade}):
                        if " → price " in row:
                            options.append(row)
                    if len(options) >= 2:
                        return options[:2]
        except (OSError, KeyError, ValueError, TypeError, AttributeError):
            pass
    return options or ['가격 확인 필요 → price {}']


def receipt(answer, held, notices, ready):
    lines = answer.splitlines()
    head, rest = lines[0], lines[1:]
    billing = next((line for line in rest if line.startswith(("요청 ", "매입 확정 "))), "")
    if billing:
        rest.remove(billing)
    if "매입 확정 " not in billing:
        return with_confirmation(answer, notices, ready)
    receipts = [line for line in rest if " → price " in line]
    reasons = [f"재호출 이유 {item['sku']} · {item['confirmed_reason'][:100]}"
               for item in ready if item.get("confirmed_reason")]
    tail = [line for line in rest if line not in receipts and not line.startswith("다음 도구 후보(")]
    summary=head+" · "+billing.replace("보류 0개",f"보류 {held}개",1)
    if held and notices:
        summary+=" · "+notices[0]
        notices=notices[1:]
    return _supply_context("\n".join([summary,*receipts,*notices,*reasons,*tail]))


def execute_buy(items, kit, *, deadline=None, window_open=None, on_closed=None, preview=False,
                reason=None, repeat=False, confirmation=None):
    blocked=reopen_error(items,kit,time.time())
    if blocked:
        return _reply(error=blocked)
    if preview:
        return _execute_buy(items, kit, deadline=deadline, window_open=window_open, preview=True)
    try:
        ready, notices = confirmation_gate(items, kit, reason, repeat=repeat, standing=window_open is not None,
                                           confirmation=confirmation)
    except (OSError, ValueError, KeyError, TypeError, httpx.HTTPError) as exc:
        return _reply(error=f"매입 전 재고 확인 {type(exc).__name__}")
    held = sum(i["qty"] for i in items) - sum(i["qty"] for i in ready)
    if not ready:
        return receipt("OK\n매입 확정 0개 · 보류 0개 · 거절 0개 · 결제 0크레딧", held, notices, [])
    result = _execute_buy(ready, kit, deadline=deadline, window_open=window_open, on_closed=on_closed)
    return receipt(result, held, notices, ready)


def _execute_buy(items, kit, *, deadline=None, window_open=None, on_closed=None, preview=False):
    import time

    blocked=reopen_error(items,kit,time.time())
    if blocked:
        return _reply(error=blocked)
    assortment = assortment_signals()
    allowed_trial = assortment["eligible_trials"](Path("."), time.time()) if assortment and "eligible_trials" in assortment else set()
    selected = {row["sku"]: row["qty"] for row in items}
    request = {"selected": selected, "requested_grades": {
        row["sku"]: row["grade"] for row in items if row.get("grade") is not None}}
    if preview:
        request["preview"] = True
    if window_open is not None:
        request["window_open"] = window_open
    stop=purchase_deadline(time.time())
    request["deadline"] = min(deadline, stop) if deadline is not None else stop
    request["record_rejections"] = True
    trial_skus = sorted(set(selected) & allowed_trial)
    if trial_skus:
        request["trial_skus"] = trial_skus
    current=sellthrough_snapshot()
    cover=buy_stock_days(items,current)
    comparison=current.get("comparisons") or {}
    source = Path("toolsrc/look/logic.py")
    units = runpy.run_path(str(source))["latest_inventory_units"]() if source.is_file() else None
    try:
        result = _call("restock", request, kit if preview else PurchaseWindow(kit,items))
    except PurchaseClosed:
        return _reply(error=PURCHASE_CLOSED)
    cover_evidence = {}
    recent_cover = buy_cover(items, dict(result,for_observation=preview), units, time.time(), kit, evidence=cover_evidence)
    cover = recent_cover or cover
    legacy_projection = [] if recent_cover and any("저장값 불일치" in row or "재고 약 " in row or "소진 미관측" in row or "보유 0개" in row for row in recent_cover) else stock_projection(result, selected)
    save_quote_market(result,current,preview)
    requested = sum(selected.values())
    if result.get("open") is False:
        if time.time() >= stop:
            return _reply(error=PURCHASE_CLOSED)
        requested = sum(row["qty"] for row in items)
        if on_closed is not None:
            saved = on_closed(result, items)
            for item in items:
                if item.get("confirmed_reason"):
                    confirmation_log("reserved", item, reason=item["confirmed_reason"], bought=0)
            head=f"요청 {requested}개 · 견적 0개 · 매입 확정 0개 · 보류 0개 · 거절 0개 · 다음 창 예약 {requested}개"
            if result.get("deferral"):
                head+=f" · 남은 {result['remaining_s']:.0f}초 < 15초"
            return _reply(head, f"다음 창 예약으로 저장: {saved[:136]}",
                          *cover, *visible_storage()[:1], *cached_projection(items, assortment, time.time()))
        return _reply(f"요청 {requested}개 · 견적 0개 · 매입 확정 0개 · 보류 0개 · 거절 {requested}개 · 결제 0크레딧",
                      "공급 창 닫힘", *cover, *visible_storage()[:1], *cached_projection(items, assortment, time.time()),
                      details="data/restock.json")
    if preview:
        storage=visible_storage(result)
        lines = []
        for quote in result.get("quote_observations", []):
            money = "/".join(f"{x['grade']} 바닥 순이익 {x['floor_margin'] if x['floor_margin'] is not None else '?'}"
                             f" 비교 {x['basis'] or '없음'}" for x in quote["comparison"])
            pct = quote["balance_pct"]
            levels = "/".join(f"{u['grade']}등급 공급 후 12시간 이상 보유 재고 {u['held_12h']}개"
                              + (f"·남은 기한 {u['hours_left']}h" if u["hours_left"] is not None else "")
                              for u in quote["units"])
            lines.append(quote_prices(quote,comparison) + f" · 잔고 {pct if pct is not None else '?'}% · {money} · {levels}")
        lines.extend(f"{sku} {reason}" for sku, reason in result.get("selection_limits", {}).items())
        lines.extend(f"{event['sku']} {event['skip']}" for event in result.get("log", [])
                     if event.get("skip") and not any(quote["sku"] == event["sku"] for quote in result.get("quote_observations", [])))
        quote = next((quote for quote in result.get("quote_observations", ()) if quote["pass_checks"]), {})
        spent = quote.get("total_payment")
        summary=_reply("미리보기 · 결제 0건", *(lines[:2] or ["확인된 견적 없음"]),
                       *cover[:1], cash_impact(spent, preview=True), *storage[:1], *cover[1:],
                       *storage[1:], *legacy_projection, details="data/standing_buy/buy_market_quote.jsonl" if comparison else "data/standing_buy/quote_observations.jsonl")
        approved={quote["sku"] for quote in result.get("quote_observations",[]) if quote["pass_checks"]}
        executable=[{k:item[k] for k in ("sku","qty","grade") if item.get(k) is not None} for item in items if item["sku"] in approved]
        if quote and Path("toolsrc/look/logic.py").is_file():
            view=runpy.run_path("toolsrc/look/logic.py")
            now=time.time()
            d=view["read"]("data/look.json",{})
            if d.get("window_open") and 0<=now-d["ts"]<180 and now<purchase_deadline(now):
                evidence=view["market_snapshot"]()
                if 0<=now-evidence.get("as_of",0)<=1800:
                    batch=view["observe_lots"](now,d["window"].get("opens_at"),d.get("next_supply_open"),d.get("balance"),view["latest_inventory_units"](),dict(evidence,quote_sku=quote["sku"]),detail=True)
                    row=next((r for r in batch if r["sku"]==quote["sku"]),None)
                    if row:
                        options=row["options"]
                        real=next((v for v in options if not v["estimated"] and v["qty"]==quote["quantity"]),None)
                        panel=view["lot_lines"]([row])
                        extra=[]
                        if real:
                            debt=real["storage_assumed"]
                            delta=real["delta_mid"]
                            if real["qty"]==1 and delta<0<=delta+debt:
                                extra.append(f"1개 Δ{delta:+}원은 미납 {debt:,}원 전액 부담 · 묶음은 같은 미납 한 번")
                            elif real["qty"]>1:
                                extra.append(f"묶음 실견적 {real['qty']}개 {real['grade']} 결제예상 {quote['total_payment']:,}원 · 현금 Δ하/중 {real['delta_low']:+}/{delta:+}원")
                            for example in view["preview_examples"](row)[1:]:
                                q=int(example.split("개",1)[0])
                                v=next(x for x in options if x["qty"]==q)
                                extra.append(f"같은 미납 {q}개 Δ하/중 {v['delta_low']:+}/{v['delta_mid']:+}원 추정"+example[example.index(" → "):])
                        if real and real.get("schedule"):
                            facts=view["schedule_line"](real["schedule"])
                            panel=[panel[0],facts,panel[2]]
                            summary="\n".join(l for l in summary.splitlines() if "보정 수요" not in l or (real["grade"]+" 공급 간격") in l)
                        summary=summary.replace("미리보기 · 결제 0건","미리보기 · 결제 0건"+(" · "+extra[0] if extra and " → " not in extra[0] else "")+"\n"+"\n".join([x for x in extra if " → " in x]+panel[1:4]),1)
        summary=summary.replace("미리보기 · 결제 0건","미리보기 · 결제 0건 · 매입 전 "+datetime.fromtimestamp(time.time()).strftime("%H:%M:%S"),1)
        observed_sizes={(q["sku"],q["quantity"]) for q in result.get("quote_observations",[]) if q.get("pass_checks")}
        if any((item["sku"],item.get("qty")) not in observed_sizes for item in executable):
            summary=summary.replace("미리보기 · 결제 0건","미리보기 · 결제 0건 · 요청과 견적 수량 차이, 재확인")
            executable=[]
        rendered=preview_next(summary,executable)
        basket=result.get("quote_observations",())
        if len(basket)>1 and time.time()<stop:
            try:
                view=runpy.run_path("toolsrc/look/logic.py")
                now=time.time()
                state=view["read"]("data/look.json",{})
                stock=view["latest_inventory_units"]()
                prices=view["read"]("data/prices.json",{})
                ready=view["sellable_units"](stock or [],view["read"]("data/reserved.json",{}),now)
                forecast=view["learning_snapshot"](now,ready,prices).get("forecast",{})
                evidence=view["basket_lines"](basket,now,(state.get("window") or {}).get("opens_at"),
                           state.get("balance"),stock,view["market_snapshot"](),forecast,prices)
            except (KeyError,TypeError,ValueError,AttributeError,OSError,IndexError):
                evidence=[q["sku"]+" 회수 자료 미확인" for q in basket]
            lines=[line for line in rendered.splitlines() if not line.startswith("견적별 ")]
            lines[2:2]=["복합 견적 "+line for line in evidence]
            rendered=chr(10).join(lines)
        return rendered
    log = result.get("log", [])
    quoted = result.get("quoted_units", {})
    limits = result.get("selection_limits", {})
    confirmed = {}
    stopped = any(row.get("skip") == "time budget" for row in log)
    labels = {"25%": "잔고 25% 예산", "time budget": "공급 창·견적 시간",
              "food quote": "식품 견적 기준 미충족", "shelf<24h": "남은 기한 24시간 미만",
              "pile": "오래 쌓인 재고", "goods C cost cap": "C 공산품 원가 기준"}
    details = []
    causes = []
    urgent = []
    unsettled = 0
    evidence = {}
    settled_grades = {}
    for quote in result.get("quote_grades", []):
        index = quote["log_index"]
        if index < len(log):
            event = log[index]
            code = event.get("code")
            if type(code) is int and 200 <= code < 300 and event.get("bought"):
                settled_grades.setdefault(quote["sku"], Counter()).update(quote["grades"])
    for sku, qty in selected.items():
        events = [r for r in log if r.get("sku") == sku]
        filled = sum(r.get("bought", 0) for r in events
                     if type(r.get("code")) is int and 200 <= r["code"] < 300)
        confirmed[sku] = filled
        evidence[sku] = {"requested": qty, "quoted": quoted.get(sku, 0), "bought": filled}
        if sku in cover_evidence:
            evidence[sku]["stock_cover"] = cover_evidence[sku]
        if filled == qty:
            continue
        latest = events[-1] if events else {}
        if latest.get("skip"):
            reason = labels.get(latest["skip"], latest["skip"])
            if latest.get("supply_wait_s") is not None:
                reason += " · 공급 요청 제한"
        elif latest.get("paid") and not (type(latest.get("code")) is int and 200 <= latest["code"] < 300):
            unsettled += qty - filled
            reason = f"결제 뒤 정산 미확인 ({latest.get('code') or '응답 없음'})"
            urgent.append(reason)
        elif type(latest.get("code")) is int and not 200 <= latest["code"] < 300:
            reason = f"공급 HTTP {latest['code']}"
            if latest["code"] in (401, 403) or latest["code"] >= 500:
                urgent.append(reason)
        else:
            reason = limits.get(sku) or ("공급 창·견적 시간" if stopped else "적격 매입 견적 없음")
        causes.append(reason)
        evidence[sku]["reason"] = reason
        details.append(f"{sku} {qty}/{quoted.get(sku, 0)}/{filled}개 · {reason}")
    bought = sum(confirmed.values())
    paid = sum(row.get("paid", 0) for row in log)
    trials = [row for row in result.get("trial_quotes", ())
              if row["log_index"] < len(log) and type(log[row["log_index"]].get("code")) is int
              and 200 <= log[row["log_index"]]["code"] < 300 and log[row["log_index"]].get("bought")]
    balance = None
    if bought:
        try:
            synchronized = _call("inventory_sync", {}, kit)
            balance = (synchronized or {}).get("balance")
        except (OSError, ValueError, httpx.HTTPError) as exc:
            urgent.append(f"재고 동기화 {type(exc).__name__}")
        try:
            if trials:
                assortment["record_trials"](Path("."), trials, time.time())
        except (OSError, ValueError) as exc:
            urgent.append(f"시험 매입 기록 {type(exc).__name__}")
    pricing = f" · 매입 재고 {bought}개 가격 확인 필요" if bought else ""
    if assortment and "record_buy_evidence" in assortment:
        try:
            assortment["record_buy_evidence"](Path("."), time.time(), evidence)
        except OSError:
            details.append("매입 관측 기록 지연")
    unfilled = [f"미확정 {requested - bought}개 · " + " · ".join(dict.fromkeys(causes))] if causes else []
    grades = ["확정 등급 " + " · ".join(f"{sku} " + " ".join(f"{g} {n}개" for g, n in sorted(counts.items()))
                                      for sku, counts in settled_grades.items())] if settled_grades else []
    stock = assortment["native_prices_coverage"](Path("."), time.time(), set(selected))[:3] if assortment else []
    demand = []
    for item in items:
        if item.get("confirmed_reason"):
            confirmation_log("result", item, reason=item["confirmed_reason"], bought=confirmed[item["sku"]],
                             quoted=quoted.get(item["sku"], 0),
                             channel="standing" if window_open is not None else "direct",
                             failure=evidence[item["sku"]].get("reason"))
    if trials:
        demand.insert(0, "시험 매입 " + ", ".join(f"{r['sku']} {r['grade']} 1개" for r in trials))
    failures = [quote for quote in result.get("quote_observations", ()) if not quote["pass_checks"]]
    amounts = [quote_prices(quote,comparison) for quote in (failures or result.get("quote_observations",()))[:2]]
    repeat_note=[]
    if unfilled and not bought:
        repeat_note=['정산·재고 확인 → look {}'] if unsettled else ['공급·재고 변동 확인 → look {}']
    if time.time() >= stop and requested > bought:
        urgent.insert(0, PURCHASE_CLOSED)
        repeat_note = []
    storage=visible_storage(result)
    pending = f" · 정산 미확인 {unsettled}개" if unsettled else ""
    calls = confirmed_price_calls(settled_grades) if bought else []
    if bought:
        stamp=datetime.fromtimestamp(time.time()).strftime("%H:%M:%S")
        cover=[]
        legacy_projection=[]
        current=(synchronized or {}).get("units") if balance is not None else None
        if not isinstance(current,(list,dict)):
            try:
                current=json.loads(Path("data/stock.json").read_text()).get("units") if balance is not None else None
            except (OSError,ValueError):
                current=None
        if isinstance(current,dict):
            current=current.values()
        after=Counter((u.get("sku"),u.get("grade")) for u in current or () if isinstance(u,dict))
        amounts_now=" ".join(f"{sku}/{g} {after[sku,g]}개" for sku,groups in settled_grades.items() for g in groups) if current is not None else "미확인"
        grades.insert(0,f"매입 후 {stamp} 보유 {amounts_now} · 동기화 잔고 {balance if balance is not None else '미확인'}")
    return _reply(f"요청 {requested}개 · 견적 {sum(quoted.values())}개 · 매입 확정 {bought}개 · 보류 0개 · 거절 {requested-bought-unsettled}개" + pending + f" · 결제 {paid:,}크레딧" + pricing,
                  *calls, *grades, *unfilled, *demand,
                  *cover[:1], cash_impact(paid, balance), *amounts, *storage[:1], *cover[1:], *repeat_note, *unfilled, *storage[1:],
                  *legacy_projection, *grades, *demand, *stock, *details,
                  error=" · ".join(dict.fromkeys(urgent)) or None,
                  details="data/standing_buy/buy_market_quote.jsonl" if comparison else "data/restock.json")


ID = re.compile(r"[A-Za-z0-9_-]{1,40}")
CODE_LIKE = re.compile(r"[gG][0-9a-fA-F]{2,}")


def sku_words(text):
    return re.sub(r"[\W_]+", "", text.casefold())


def sku_catalog():
    try:
        rows=json.loads(Path("data/catalog.json").read_text(encoding="utf-8"))
    except (OSError,ValueError):
        return {}
    if isinstance(rows,dict):
        rows=rows.values()
    return {row["sku"]:str(row.get("name") or row["sku"]) for row in rows if isinstance(row,dict) and row.get("sku")}


def resolve_sku(value, products=None):
    if not isinstance(value,str) or not value.strip() or len(value.strip())>100:
        return None,"SKU 또는 품목명을 적으세요."
    value=value.strip()
    products=sku_catalog() if products is None else products
    if isinstance(products,set):
        products={sku:sku for sku in products}
    if not products and ID.fullmatch(value):
        return value,None
    folded={sku.casefold():sku for sku in products}
    if exact:=folded.get(value.casefold()):
        return exact,None
    key=sku_words(value)
    if CODE_LIKE.fullmatch(value):
        matches=[sku for sku in products if sku.casefold().startswith(value.casefold())]
    else:
        names={sku:[sku_words(part) for part in name.split("/")] for sku,name in products.items()}
        if not key:
            return None,f"'{value[:38]}' 품목명을 확인해 주세요."
        exact=[sku for sku,parts in names.items() if key in parts]
        matches=exact or [sku for sku,parts in names.items() if any(key in part for part in parts)]
    if len(matches)==1:
        return matches[0],None
    if not matches:
        return None,f"'{value[:38]}' 카탈로그 일치 없음"
    shown=" / ".join(f"{sku} {products[sku].split('/')[0][:20]}" for sku in sorted(matches)[:7])
    extra=f" 외 {len(matches)-7}개" if len(matches)>7 else ""
    return None,f"'{value[:30]}' 후보 {shown}{extra}"


def buy_items(items, known=None):
    valid, skipped, seen = [], [], set()
    for index, row in enumerate(items, 1):
        item = row if isinstance(row, dict) else {}
        sku, qty, grade = (item.get(key) for key in ("sku", "qty", "grade"))
        label = sku[:24] if isinstance(sku, str) and sku else f"{index}번째 품목"
        if isinstance(grade, str):
            grade = grade.strip().upper()
        if type(qty) is not int or qty < 1:
            skipped.append(f"{label} 양의 정수 수량 필요")
        elif grade not in (None, "A", "B", "C"):
            if isinstance(grade, str) and len(grade) <= 2:
                skipped.append(f"{label} 등급 {grade} 제외 · 허용 A/B/C 또는 생략(허용 등급 모두)")
            else:
                skipped.append(f"{label} 등급 입력 제외 · 허용 A/B/C 또는 생략(허용 등급 모두)")
        else:
            sku, reason=resolve_sku(sku, known)
            if reason:
                skipped.append(reason)
            elif sku in seen:
                skipped.append(f"{sku} 중복 항목 제외")
            else:
                valid.append({"sku": sku, "qty": qty, "grade": grade})
                seen.add(sku)
    return valid, skipped


def skipped_items(result, skipped):
    if not skipped:
        return result
    body = result.rsplit("\n", 1)[0]
    return _supply_context(body.replace("\n", "\n입력 제외 " + " / ".join(skipped)[:140] + "\n", 1) if "\n" in body else body + "\n입력 제외 " + " / ".join(skipped)[:140])


def _request(args, kit):
    # The model can choose these values. Fixtures and original tool flags are
    # accepted only in runner tests through the injected test callable.
    if TOOL_NAME == "buy":
        items = args.get("items")
        repeat = args.get("repeat") is True
        reason = args.get("reason")
        confirmation = args.get("confirmation")
        if confirmation is not None:
            if not isinstance(reason, str) or not reason.strip():
                return _reply(error="reason에 실제 재호출 이유를 적으세요.")
            matched = [row for row in confirmation_state().values()
                       if isinstance(confirmation, str) and row["id"] == confirmation]
            if not matched:
                return _reply(error="유효한 보류 항목이 없습니다.")
            items = [row["item"] for row in matched]
            args = dict(args, mode="reserve" if matched[0].get("reserve") else None)
            repeat = matched[0].get("repeat") is True
        if args.get("mode") == "cancel":
            try:
                cancelled, error = _standing_module()["cancel"]()
            except (OSError, ValueError) as exc:
                return _reply(error=f"예약 취소 {type(exc).__name__}")
            return _reply("예약 취소됨" if cancelled else "취소할 예약 없음", error=error)
        if args.get("mode") == "reserve" and (
                args.get("same_as_last") is True or items == "same as last order"):
            return reserve_with_confirmation(None, True, kit, reason, repeat, confirmation)
        if not isinstance(items, list) or not items:
            return _reply(error="items에 한 개 이상의 품목을 지정하세요.")
        valid, skipped = buy_items(items)
        if not valid:
            return _reply(" / ".join(skipped), error="유효한 매입 품목 없음")
        if args.get("mode") == "reserve":
            return skipped_items(reserve_with_confirmation(valid, False, kit, reason, repeat, confirmation), skipped)
        if args.get("mode") == "preview" or args.get("dry_run") is True:
            return skipped_items(execute_buy(valid, kit, preview=True), skipped)
        if Path("../meta/agent/harness/standing_buy.py").is_file():
            module = _standing_module()
            module["record_start"]("direct")
            with module["exclusive"]() as acquired:
                if not acquired:
                    return _reply(error="예약 매입 집행 중")
                try:
                    module["remember_request"](valid)
                except (OSError, ValueError) as exc:
                    return _reply(error=f"매입 기록 {type(exc).__name__}")
                result = execute_buy(valid, kit, reason=reason, repeat=repeat, confirmation=confirmation,
                                     on_closed=lambda window, ready: module["save_late"](ready, window, repeat))
        else:
            result = execute_buy(valid, kit, reason=reason, repeat=repeat, confirmation=confirmation)
        return skipped_items(result, skipped)
    if TOOL_NAME == "price":
        if args.get("mode") == "trend":
            result = _call("market_trend", {}, kit)
            return _reply(f"시장 시세 {result.get('sku_count', 0)}종 갱신", details="data/trend.json")
        sku, grade, price = (args.get(k) for k in ("sku", "grade", "credits"))
        if not (isinstance(sku, str) and grade in ("A", "B", "C")
                and type(price) is int and 1 <= price <= 20_000_000):
            return _reply(error="sku, A·B·C grade, 양의 정수 credits를 확인하세요.")
        _call("inventory_sync", {}, kit)
        result = _call("price_rule", {"requested": {"sku": sku, "grade": grade, "credits": price}}, kit)
        if result.get("error"):
            return _reply(error=result["error"])
        return _reply(f"{sku} {grade} {result['units']}개 가격 {result['min']:,}~{result['max']:,}크레딧",
                      details="data/prices.json")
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


def visible_storage(result=None):
    source=Path("toolsrc/look/logic.py")
    if not source.is_file():
        return []
    views=runpy.run_path(str(source))
    display=views.get("current_storage")
    if not display:
        return []
    lines=display()
    if result and result.get("quote_observations"):
        first=result["quote_observations"][0]
        amount=views["storage_amount"](first.get("inventory_storage_fields",{}))
        if amount is None:
            amount=views["storage_amount"](first.get("storage_fields",{}))
        if amount is not None:
            lines[0]="견적 전 보관비 미납 "+views["credit"](amount)+" · "+lines[0].split(" · ",1)[1]
    return lines


def visible_missed_demand(kit, mode, items=()):
    import time
    source=Path("toolsrc/look/logic.py")
    if not source.is_file():
        return []
    tools=runpy.run_path(str(source))
    snapshot=tools["market_snapshot"]()
    demand=snapshot.get("missed_demand") or {}
    items=items if isinstance(items,(tuple,list)) else ()
    warnings=[f"{sku} 시장 공급 기록 없음 · 살 수 없을 가능성" for sku in dict.fromkeys(
        resolve_sku(item.get("sku"))[0] for item in items if isinstance(item,dict))
        if sku in demand.get("absent",[])]
    if mode=="demand":
        return tools.get("missed_lines",lambda *_a,**_kw:[])(snapshot,limit=4,concise=True)+warnings
    recent=tools["read"]("data/look.json",{}).get("window") or {}
    if type(recent.get("opens_at")) is int and type(recent.get("closes_at")) is int:
        if recent["opens_at"]<=time.time()<recent["closes_at"]:
            facts=tools.get("missed_lines",lambda *_a,**_kw:[])(snapshot,limit=2,concise=True)
            return warnings+facts
    return warnings


def _buy_result(args, kit):
    mode = args.get("mode")
    if mode == "confirmation_stats":
        return confirmation_stats()
    if mode=="demand":
        return _reply(*(visible_missed_demand(kit,mode) or ["품절 수요 자료 갱신 중"]),
                      details="data/market_observations.json")
    if mode != "cancel" and time.time() >= purchase_deadline(time.time()):
        return _reply(error=PURCHASE_CLOSED)
    if mode in ("cancel", "preview") or args.get("dry_run") is True:
        return _request(args, kit)
    try:
        source = Path("../meta/agent/harness/standing_buy.py")
        receipt = (_standing_module()["execute"](kit) if source.is_file() else None)
    except (OSError, ValueError) as exc:
        return _reply(error=f"예약 조회 {type(exc).__name__}")
    if not receipt:
        demand=visible_missed_demand(kit,mode,args.get("items") or ())
        answer=_request(args, kit)
        if not demand or "미리보기" in answer or "매입 확정 " in answer or "보류 재호출 " in answer:
            return answer
        return merge_buy_observation(answer,demand)
    if mode == "reserve" or "예약 창 종료" in receipt:
        answer = _request(args, kit)
        return _supply_context(answer + "\n예약 집행 " + receipt)
    return _reply("예약 집행 " + receipt, "현재 호출에서는 예약 목록을 처리했습니다.")

def sale_schedule(answer,now):
    if not isinstance(answer,str) or not answer or answer=="OK":
        return answer
    when=("12-14 00:00 KST부터 예약·시험 포함 매입 중단" if "12-14 00:00" not in answer else "")
    floor="12-14 12:00 식품 원가 40% 하한"+(" 적용 중" if now>=PURCHASE_CUTOFF+43200 else " 예정")
    selling='남은 재고 회전 → stats {"action":"turnover"}' if now>=PURCHASE_CUTOFF else ""
    return answer+"\n"+" · ".join(x for x in (when,floor,selling) if x)


def run(args, kit):
    answer=sale_schedule(_buy_result(args,kit),time.time())
    now=time.time()
    if REOPEN_START<=now<REOPEN_END:
        try:
            view=runpy.run_path("toolsrc/look/logic.py")
            panel=view["reopen_panel"](now,view["latest_inventory_units"]())
        except (OSError,TypeError,KeyError,IndexError,ValueError,AttributeError):
            panel=["재개 품목 재고·원장 갱신 필요"]
        lines=answer.replace("12-14 00:00 KST부터 예약·시험 포함 매입 중단",_calendar["reopening_text"]()).splitlines()
        return quote_first(lines,panel)
    if args.get("dry_run") or args.get("mode") not in ("preview","demand",None) or time.time()>=PURCHASE_CUTOFF:
        return answer
    try:
        view=runpy.run_path("toolsrc/look/logic.py")
        state=view["read"]("data/look.json",{})
        opening=(state.get("window") or {}).get("opens_at")
        return view["unmet_options"](answer,time.time(),view["market_snapshot"](),view["latest_inventory_units"](),
                                    state.get("balance"),opening,args.get("items") or (),True)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,IndexError):
        return answer


def quote_first(lines,panel):
    # Presentation only. Keep the receipt / failure intact and put the actual
    # quote and any pending price action before hypothetical lot sizes.
    if not lines:return chr(10).join(panel)
    front=[];other=[];examples=[]
    for line in lines[1:]:
        if '→ buy ' in line and '"preview"' in line:
            examples.append(line)
        elif (line.startswith(("매입 보류 ","미리보기","견적 ","견적별 ","현재 견적 ","견적 전 보관비 ","확인된 견적 없음","보류 ","거절 ","복합 견적","공급 창 닫힘"))
              or "미가격" in line and "→ price " in line or "보류 재호출" in line):
            front.append(line)
        else:
            other.append(line)
    return chr(10).join([lines[0],*front,*panel,*other,*examples])

"""Decision support for the Shop harness. No direct purchasing, signing or posting."""
from collections import Counter
import hashlib
import json
import re
import time

SKU=re.compile(r"G[0-9a-f]{8}",re.I)


def read(path):
    return json.loads(path.read_bytes())


def fingerprint(doc):
    return hashlib.sha256(json.dumps(doc, sort_keys=True, separators=(",",":")).encode()).hexdigest()


def cap_args(root, args, now):
    """Intersect current owner orders, fresh evidence and the model's narrower limits.
    v5 still checks stock, expiry, pack, exclusions, evidence, funds and live window.
    """
    if not isinstance(args,dict) or set(args)-{"qty_override","exclude_skus","max_items"}:
        raise ValueError("arguments")
    skipped=args.get("exclude_skus",[])
    amounts=args.get("qty_override",{})
    if (type(skipped) is not list or type(amounts) is not dict or len(amounts)>12 or len(skipped)>50
            or any(type(x) is not str or not SKU.fullmatch(x) for x in [*skipped,*amounts])
            or any(type(q) is not int or not 1<=q<=3 for q in amounts.values())):
        raise ValueError("limits")
    info=read(root/"app/store-presence/owner-summary.json")
    plan=info["plan"]
    owner=read(root/"restock_owner_orders.json")
    policy=read(root/"policy.json")
    if (plan.get("version")!=2 or plan.get("active") is not True or not 0<=now-plan["generated_at"]<=240
            or info.get("pending")!=0 or not info.get("stock_current") or policy.get("allow_restock") is not True
            or plan["owner"]!=fingerprint(owner) or plan["policy"]!=fingerprint(policy)):
        raise ValueError("plan not current")
    live=read(root/"app/market-control/shop_catalog.json")
    if live.get("source")!="authenticated_inventory" or not 0<=now-live["generated_at"]<90:
        raise ValueError("inventory not current")
    held=Counter()
    for row in live["rows"]:
        held[row["sku"]]+=row["quantity"]
    pins={r["sku"]:r["qty"] for r in owner["orders"] if r.get("source")=="owner" and r.get("pinned") is True}
    approved={r["sku"] for r in owner.get("owner_approved_goods",[])}
    candidates={v["sku"]:v for v in plan["targets"]}
    # A queue can be updated independently of the evidence worker. Never add a new line.
    queue=read(root/"restock_order_queue.json")
    auto={r["sku"]:r["qty"] for r in queue.get("orders",[]) if r["sku"] not in pins}
    skip=set(skipped)|set(policy.get("goods_clearance_prices",{}))
    override={}
    for sku,base in {**pins,**auto}.items():
        if sku in skip:
            continue
        item=candidates.get(sku)
        if (not item or type(base) is not int or base<1 or type(item["cap"]) is not int
                or item["source"]!=("owner" if sku in pins else "auto")
                or item.get("profit") is None or item["profit"]<=0):
            skip.add(sku)
            continue
        cap=min(base,item["base"],item["cap"],amounts.get(sku,base))
        if cap<=0 or held[sku]>=cap or (sku in auto and held[sku]):
            skip.add(sku)
        elif sku in approved and cap!=base:
            # A quantity approved as an increment is not a pinned target.
            skip.add(sku)
        elif cap<base:
            if len(override)<12:
                override[sku]=cap
            else:
                skip.add(sku)
    # Separate owner approvals are never expanded by this advisor.
    for sku in approved-set(pins)-set(auto):
        if sku in amounts or sku not in candidates:
            skip.add(sku)
    if len(skip)>50:
        raise ValueError("cannot safely encode exclusions")
    return dict(args,qty_override=override,exclude_skus=sorted(skip))


def decision_context(root):
    try:
        info=read(root/"app/store-presence/owner-summary.json")
        plan=info["plan"]
        if not plan.get("active") or not 0<=time.time()-plan["generated_at"]<=240:
            raise ValueError("not current")
        choices=sorted([x for x in plan["targets"] if x["cap"]>x["held"] and x["profit"]>0],
                       key=lambda x:-x["profit"])
        candidates=[(x["sku"],x["held"],x["cap"],x["profit"],x["sold"],x["expired"]) for x in choices[:12]]
        return ("현재 24시간 기간 손익 추정 "+str(info["period_net"])+"크레딧. 사입 후보 "
                "[품번,보유,목표상한,추정 개당 이익,판매,폐기] "+json.dumps(candidates,separators=(",",":"))+
                ". 상한은 의무 구매량이 아닙니다. 입고창·현금·실제 수요를 보고 더 줄이거나 보류하세요. "
                "supply_batch만 사용하며 제외한 품목을 단건 도구로 다시 사지 마세요. "
                "보관비와 폐기 위험은 이미 반영됐습니다.")
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        return "사입 근거 갱신 중입니다. 추가 매입은 보류하세요."


def customer_context(mind, ev):
    """Collect all live stock once per pending turn. Never reuse a quote across buyers."""
    from onj_service import price_sheet
    if ev.done.is_set() or not ev.reply_by or ev.reply_by-time.monotonic()<5:
        return ""
    if getattr(ev,"verified_sheet",None) and time.monotonic()-ev.sheet_time<12:
        return ev.verified_sheet
    try:
        # v16 returns its full, reservation-filtered inventory for an empty items array.
        out=mind.toolbox.call("shop_inventory",{"items":[]},deadline=min(ev.reply_by-2,time.monotonic()+4))
        if out.get("ok") is not True or out["result"].get("ok") is not True:
            return ""
        counts=Counter((row["sku"],row["grade"]) for row in out["result"]["items"])
        sheet=price_sheet(mind.root,ev.claim,counts)
        if not sheet or ev.done.is_set():
            return ""
        ev.verified_sheet=sheet
        ev.sheet_time=time.monotonic()
        return sheet
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        return ""


def customer_guidance():
    return ("실물과 조건이 정확히 일치하면 요청 수량, 등급, 최종가와 기한을 간결하게 먼저 알려주세요. "
            "단순 문의는 원하는 상품 하나를 쉽게 고를 수 있게 짧게 답하고 동일 조건을 재질문하지 마세요. "
            "확정 주문은 발급기에서 다시 검증합니다. 추천·비교 요청에서만 요청 조건에 맞는 청산 우선 상품을 검토하고 "
            "상품 등급과 보증 유무를 정확히 안내하세요. 가격을 임의 변경하거나 대체품을 자동 발급하지 마세요.")

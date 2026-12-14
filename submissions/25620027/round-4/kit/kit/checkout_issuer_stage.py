# [SUNGJINHO 추가 파일] 공식 Round 4 키트 v5.3에는 없는 파일. 역할은 kit/README.md 참고. 코드는 마감 때 돌던 그대로다.
"""Pinned issuer hand-off preparation for a verified server checkout turn."""

from dataclasses import replace
import re

from adapter_checkout import OfferProof, evaluate_issue
from checkout_policy import PURCHASE


TOTAL_BUDGET = re.compile(r"총\s*(?:예산|금액|액수)|합계|합쳐|합산|통틀어|전체|모두|전부|두\s*(?:상품|품목|물건)")


def scoped_request_budget(request, turn, raw_text):
    """Leave a shared limit in place when the customer capped the whole basket."""
    orders = [line for line in turn.lines if line["mode"] in PURCHASE]
    cap = request.get("budget")
    price_limits = {line["max_price"] for line in orders if "max_price" in line}
    if (len(orders) > 1 and type(cap) is int and cap in price_limits and len(price_limits) < len(orders)
            and "total_budget" not in request and not TOTAL_BUDGET.search(raw_text)):
        return {key: value for key, value in request.items() if key != "budget"}
    return request


def eligible_for_turn(turn, task, candidates, prices, *, recovery=None, order=None):
    """Reduce the existing eligible inventory before any new signing."""
    if turn is None:
        return candidates
    if turn.task != task:
        return []
    predecessor = None
    if order is not None:
        turn = replace(turn, lines=tuple(line for line in turn.lines
                       if line["id"] == order["id"] or line["mode"] in ("reject", "defer")))
    if recovery:
        predecessor, prior = recovery
        turn = replace(turn, prior={predecessor: prior})
    proposals = {}
    proofs = {}
    for unit in candidates:
        identity = unit["unit"]
        ref = "eligible:" + identity
        price = prices[identity]["price"]
        proposals[ref] = {"digest": ref, "task": task, "sku": unit["sku"], "unit": identity,
                          "grade": unit["grade"], "price": price, "iat": turn.now,
                          "market_certificate": unit.get("cert")}
        proofs[ref] = OfferProof(turn.turn, True, True, unit, prior_digest=predecessor,
                                 payment_state="unpaid" if predecessor else None)
    allowed = set(evaluate_issue(turn, proposals.values(), proofs)["allow"])
    return [unit for unit in candidates if "eligible:" + unit["unit"] in allowed]


def stage_fulfill_kernel(source):
    anchor = "        record_eligibility(root,task,now,available,prices)\n"
    parser = "    ticket=runpy.run_path('tools/shop_checkout_ticket_emit/logic.py')\n"
    capture = "    if holds!=original:save(path,holds)\n"
    attach = "    units=attach_food_certificates(units,fetch)\n"
    legacy_guard = "    if (intent.get('verification_first',lambda _:False)(raw_intent)"
    legacy_group = "    for group in groups:\n        visible=[u for u in units if u['sku'] in group]"
    if any(source.count(part) != 1 for part in (anchor, parser, capture, attach, legacy_guard, legacy_group)):
        raise ValueError("the pinned eligible inventory before signing was not found")
    source = source.replace(legacy_guard, '''    server_turn = getattr(kit, "checkout_turn", None)
    bound_turn = server_turn is not None and server_turn.task == task
    if not bound_turn and (intent.get('verification_first',lambda _:False)(raw_intent)''', 1)
    source = source.replace(parser, '''    if bound_turn:
        # Customer terms come from the resolved row; the original pricing and
        # eligibility functions still enforce the unit's actual facts.
        request = {key: value for key, value in request.items()
                   if key not in ("need_hours", "deadline", "grade")}
        from checkout_issuer_stage import scoped_request_budget
        request = scoped_request_budget(request, server_turn, raw_intent)
''' + parser, 1)
    source = source.replace(attach, '''    bound_orders = []
    if bound_turn:
        rows_for_orders = {"reissue"} if getattr(kit, "checkout_recovery", None) else {"issue"}
        bound_orders = [line for line in server_turn.lines if line["mode"] in rows_for_orders and line["skus"]]
        groups = [list(line["skus"]) for line in bound_orders]
        observed = {sku for line in server_turn.lines for sku in line["skus"]
                    if line["mode"] != "reject" and not line.get("previous_document_only")}
        units = [unit for unit in live.values() if unit["sku"] in observed and sale_life(unit, "", now)]
        contracts = ()
        denied = set()
        codes = set()
''' + attach, 1)
    source = source.replace(legacy_group, '''    for index, group in enumerate(groups):
        order = bound_orders[index] if bound_turn else None
        already_issued = {ticket["unit"] for ticket in tickets} if bound_turn else set()
        visible = [u for u in units if u['sku'] in group and u["unit"] not in already_issued]''', 1)
    source = source.replace(anchor, '''        if bound_turn:
            from checkout_issuer_stage import eligible_for_turn
            available = eligible_for_turn(server_turn, task, available, prices,
                                          recovery=getattr(kit, "checkout_recovery", None), order=order)
            if not available:
                continue
''' + anchor, 1)
    source = source.replace("        count=1 if len(groups)>1 else qty",
                            "        count=order.get('max_offers', 1) if order else (1 if len(groups)>1 else qty)", 1)
    return source.replace(capture, capture + '''    if server_turn is not None and server_turn.task == task:
        from checkout_native_providers import record_quotes, record_signed
        inspected = {sku for line in server_turn.lines for sku in line["skus"]}
        observed = [row for row in units if row["sku"] in inspected]
        record_quotes(kit, observed, prices, holds, inspected, task, now)
        record_signed(kit, observed, prices, tickets)
''', 1)


def stage_signature_recovery(source):
    previous = "    prior,related=previous_records(root,task,text,now)\n"
    verified = "            result=exact_issue(get,kit,root,task,text,prior,int(time.time()))\n"
    if any(source.count(anchor) != 1 for anchor in (previous, verified)):
        raise ValueError("the pinned retry and payment proof branches were not found")
    payment = "            state,receipt=proof['payment_status'](get,lambda calls:rpc(client,calls),related,now)\n"
    if source.count(payment) != 1:
        raise ValueError("the pinned predecessor payment check was not found")
    return (source.replace(previous, previous + '''    server_turn = getattr(kit, "checkout_turn", None)
    if server_turn is not None and server_turn.task != task:
        return {"reply":WAIT_PAYMENT,"state":"input_required"}
    if server_turn is not None:
        references = [line for line in server_turn.lines
                      if line["mode"] == "reissue" and line.get("previous_checkout")]
        if len(references) == 1:
            line = references[0]
            sku, = line["skus"]
            grade, = line["grades"]
            resolved = f"{sku} {grade}등급 {line['price']}원"
            prior, related = previous_records(root, task, resolved, now)
            if not prior or prior.get("digest") != line["previous_checkout"]:
                prior = None
''', 1).replace(payment, payment + '''            if server_turn is not None:
                from checkout_native_providers import record_recovery_state
                record_recovery_state(kit, prior["digest"], state, receipt,
                                      reported=bool(PAYMENT_REPORTED.search(text)))
''', 1).replace(verified, '''            if server_turn is not None:
                kit.checkout_recovery = (prior["digest"], {**prior, "task": task,
                    "sku": prior["item"], "payment_state": "unpaid"})
            try:
                result=exact_issue(get,kit,root,task,text,prior,int(time.time()))
            finally:
                if server_turn is not None:
                    del kit.checkout_recovery
''', 1))

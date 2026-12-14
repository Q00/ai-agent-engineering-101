# [SUNGJINHO 추가 파일] 공식 Round 4 키트 v5.3에는 없는 파일. 역할은 kit/README.md 참고. 코드는 마감 때 돌던 그대로다.
"""Publish the existing native price and final verification reads inside the forge transport."""

from hashlib import sha256
import json
from pathlib import Path


def _frame(kit, name, payload):
    turn = getattr(kit, "checkout_turn", None)
    if turn is None:
        return
    if not hasattr(kit, "checkout_provider_facts"):
        kit.checkout_provider_facts = []
    kit.checkout_provider_facts.append({"turn": turn.turn, "task": turn.task, "kind": name, **payload})


def _unit(row):
    return {field: row.get(field) for field in ("unit","sku","name","kind","status","grade","expires_at","cert")}


def record_quotes(kit, units, prices, holds, inspected, task, now):
    from checkout_runtime_binding import quote_evidence
    turn = getattr(kit, "checkout_turn", None)
    if turn is None or turn.task != task:
        return
    _frame(kit, "quotes", {"quotes": quote_evidence(units, prices, holds, task, now),
                           "checked_skus": sorted(set(inspected))})


def record_signed(kit, units, prices, tickets):
    turn = getattr(kit, "checkout_turn", None)
    if turn is None:
        return
    indexed = {row["unit"]: row for row in units}
    issued = {}
    recovery = getattr(kit,"checkout_recovery",None)
    for ticket in tickets:
        unit = indexed.get(ticket["unit"])
        if not unit:
            continue
        digest = sha256(ticket["checkout_jwt"].encode()).hexdigest()
        issued[digest] = {"unit": _unit(unit), "price": prices[unit["unit"]]["price"], "recovery": recovery}
    if issued:
        _frame(kit, "issued", {"issued": issued})


def record_final(kit, inventory, holds, settled):
    units, digests = settled
    _frame(kit, "final", {"units": [_unit(row) for row in inventory], "holds": holds,
                         "sold": sorted(units), "settled_digests": sorted(digests)})


def record_recovery_state(kit, predecessor, state, receipt=None, *, reported=False):
    seq = receipt.get("seq") if isinstance(receipt, dict) else None
    if state == "settled" and type(seq) is int and seq > 0:
        _frame(kit, "payment", {"predecessor": predecessor, "state": "settled", "seq": seq})
    elif state != "unpaid" or reported:
        _frame(kit, "payment", {"predecessor": predecessor, "state": "pending"})


def bound_checkout(args, kit, now, root, client, locked_issuer):
    """Route the resolved turn to the existing settlement proof and quote/issuer owners."""
    import runpy

    task = args.get("task_id")
    turn = getattr(kit, "checkout_turn", None)
    if turn is None or turn.task != task or not turn.lines:
        return None
    references = [line for line in turn.lines if line["mode"] == "reissue" and line.get("previous_checkout")]
    recovered = ()
    if len(references) == 1:
        recovery = runpy.run_path("tools/shop_signature_recovery/logic.py")
        with client(base_url=kit.market, timeout=4, trust_env=False, follow_redirects=False) as connection:
            result = recovery["retry"](args, kit, root, now, connection)
        if result.get("reply") == recovery["WAIT_PAYMENT"]:
            record_recovery_state(kit, references[0]["previous_checkout"], "pending")
        recovered = (result.get("data") or {}).get("checkout_jwts") or ()
    ordinary = ()
    if any(line["skus"] and (line["mode"] == "issue" or line["mode"] == "information"
                           and not line.get("previous_document_only")) for line in turn.lines):
        ordinary = locked_issuer(args, kit, now, root)
    tickets = list({row["checkout_jwt"]:row for row in (*recovered, *ordinary)}.values())
    return {"reply": "요청하신 품목을 확인했습니다.", "state": "input_required",
            "data": {"checkout_jwts": tickets} if tickets else None}


def stage_bound_shop_handler(source):
    head = 'def run(args,kit):\n'
    if source.count(head) != 1:
        raise ValueError("the pinned general handler entry was not found")
    return source.replace(head, head + '''    turn = getattr(kit, "checkout_turn", None)
    if turn is not None and turn.task == args.get("task_id") and not kit.testing:
        stock = runpy.run_path("tools/shop_stock_delivery/logic.py")
        result = stock["invoke_bound"](args, kit, int(time.time()), Path("state"))
        if result is not None:
            return result
''', 1)


def stage_bound_stock_delivery(source):
    head = "def invoke(args,kit,now,root):\n"
    if source.count(head) != 1:
        raise ValueError("the pinned stock delivery entry was not found")
    return source.replace(head, '''def issue_bound(args, kit, now, root):
    from checkout_issuer_stage import TOTAL_BUDGET

    task = args["task_id"]
    raw = str(args.get("text") or "")
    price = mod("shop_checkout_pricing")
    profile = visit_variant(root, task, args.get("r4_customer_profile"), now)
    if profile:
        price = mod("customer_card_read")["profile_policy"](price, profile, now)
    request = {"text": "", "qty": 1, "history": args.get("history")}
    if TOTAL_BUDGET.search(raw):
        limit = mod("shop_reply_recovery")["MAXIMUM"].search(raw)
        if limit:
            request["total_budget"] = int((limit[1] or limit[2]).replace(",", ""))
    with httpx.Client(base_url=kit.market, timeout=4, trust_env=False, follow_redirects=False) as client:
        def fetch(path):
            auth = {"Authorization": "Bearer " + kit.token("shop")} if path == "/api/inventory" else None
            response = client.get(path, headers=auth)
            response.raise_for_status()
            return response.json()
        with (root/"checkout-reservations.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            result = mod("shop_fulfill")["issue"](kit, task, request, (), {}, None, now, root, fetch, price,
                         mod("shop_quote")["price"], mod("shop_bargain")["decide"])
    return (result.get("data") or {}).get("checkout_jwts") or ()


def invoke_bound(args, kit, now, root):
    from checkout_native_providers import bound_checkout
    return bound_checkout(args, kit, now, root, httpx.Client, issue_bound)


def invoke(args,kit,now,root):
    if (answer := invoke_bound(args, kit, now, root)) is not None:
        return answer
''', 1)


def information_skus(turn, task):
    if turn is None or turn.task != task:
        return set()
    return {sku for line in turn.lines if line["mode"] == "information"
            and not line.get("previous_document_only") for sku in line["skus"]}


def stage_stockout_price(source):
    start = "    return sorted(results,key=lambda row:"
    early = "    if not skus:\n        return []\n"
    chain = "        current_rows=get('/api/inventory')['units']\n"
    fetched = "        if attached:\n            source=attached(source,get)\n"
    if any(source.count(anchor) != 1 for anchor in (start, early, chain, fetched)):
        raise ValueError("the native information quote result was not found")
    source = source.replace(early, '''    server_turn = getattr(kit, "checkout_turn", None)
    if server_turn is not None and not recommendation:
        from checkout_native_providers import information_skus
        from checkout_policy import PURCHASE
        wanted_info = information_skus(server_turn, task)
        requested_orders = {sku for line in server_turn.lines if line["mode"] in PURCHASE
                            for sku in line["skus"]} if server_turn.task == task else set()
    else:
        wanted_info = set()
        requested_orders = set()
    if not skus and not wanted_info:
        return []
''', 1)
    source = source.replace(chain, chain + '''        info_stock = [row for row in current_rows if row.get("sku") in wanted_info
                      and row.get("grade") in ("A", "B") and row.get("status") == "stock" and row.get("unit")]
''', 1)
    source = source.replace(fetched, '''        if attached:
            if info_stock:
                original_units = {row["unit"] for row in source}
                combined = {row["unit"]: row for row in (*source, *info_stock)}
                checked = attached(list(combined.values()), get)
                source = [row for row in checked if row["unit"] in original_units]
                info_stock = [row for row in checked if row["sku"] in wanted_info]
            else:
                source = attached(source, get)
''', 1)
    return source.replace(start, '''    if server_turn is not None and not recommendation:
        from checkout_native_providers import record_quotes
        factual_request = {"text": "", "qty": 1}
        facts = [row for row in info_stock if row.get("cert") and fulfill["sale_life"](row, "", now)
                 and policy["allowed"](row, factual_request, now)]
        factual_prices = {row["unit"]: policy["final_price"](row, factual_request, book, fees, quote["price"],
                          bargain["decide"], None, sold) for row in facts}
        policy["monotonic_prices"](facts, factual_prices)
        record_quotes(kit, info_stock, factual_prices, holds, wanted_info, task, now)
        observed_prices = {row["unit"]: {"price": row["price"]} for row in results if row["sku"] not in wanted_info}
        requested = set(skus) - wanted_info
        inspected = [row for row in current_rows if row.get("sku") in requested and row.get("status") == "stock"]
        stock_skus = {row.get("sku") for row in current_rows if row.get("status") == "stock"}
        record_quotes(kit, inspected, observed_prices, holds, requested | (requested_orders - stock_skus), task, now)
''' + start, 1)


def stage_final_provider(source):
    inventory = "        raw_stock=active(get('/api/inventory')['units'],now)\n"
    decision = "    current_scope=intent.get('turn_checkout_scope',lambda _:None)(text)\n"
    if any(source.count(part) != 1 for part in (inventory, decision)):
        raise ValueError("the native final inventory read was not found")
    source = source.replace(decision, '''    server_turn = getattr(kit, "checkout_turn", None)
    native_final = op == 'guard' and server_turn is not None and args.get("task") == server_turn.task
    current_scope = None if native_final else intent.get('turn_checkout_scope',lambda _:None)(text)
''', 1)
    source = source.replace("    if (intent.get('verification_first'", "    if not native_final and (intent.get('verification_first'", 1)
    source = source.replace("    if ((last and last['closed'])", "    if not native_final and ((last and last['closed'])", 1)
    return source.replace(inventory, inventory + '''        if native_final:
            from checkout_native_providers import record_final
            history = runpy.run_path('tools/supply_ledger/logic.py')['history']
            pages = list(history(get, now-900))
            if not pages or not pages[-1][2]:
                return {"allow": [], "error": "settlement ledger incomplete"}
            try:
                holds = json.loads(Path('state/checkout-reservations.json').read_bytes())
            except (OSError, ValueError):
                return {"allow": [], "error": "reservation view unavailable"}
            if not isinstance(holds, dict):
                return {"allow": [], "error": "reservation view invalid"}
            offered_units = {offer.get("unit") for offer in args.get("offers") or []}
            inventory = [row for row in raw_stock if row.get("unit") in offered_units]
            relevant_holds = {unit: hold for unit, hold in holds.items() if unit in offered_units}
            settled = check['receipt_keys'](row for batch, _, _ in pages for row in batch)
            record_final(kit, inventory, relevant_holds, settled)
            return {"allow": [], "scope_skus": [], "native_final_view": True}
''', 1)


def catalog_snapshot(toolbox):
    """Read the same catalog already maintained for the existing native scope."""
    try:
        data = json.loads((toolbox.root / "state/catalog_index.json").read_bytes()).get("items")
    except (OSError, ValueError, AttributeError):
        return ()
    if not isinstance(data, dict):
        return ()
    return tuple({**row, "sku": sku} for sku, row in data.items() if isinstance(row, dict))


def stage_entry_provider(source):
    direct = "        result=checkout_tool_call(toolbox,name,args,dispatch,now)"
    dispatch = '    out = call(toolbox,name,args)\n    if not isinstance(out,dict) or not out.get("ok"):'
    relay = '''    agent_kit.Mind.reply=lambda mind,args:guarded_reply(
        mind,args,previous_reply,agent_kit.time.time(),previous_call)'''
    if any(source.count(part) != 1 for part in (direct, dispatch, relay)):
        raise ValueError("the active A2A dispatcher and relay were not found")
    return (source.replace(direct, '''        from checkout_runtime_binding import configured_binding
        binding = configured_binding(toolbox, name, args, int(now))
        result=checkout_tool_call(toolbox,name,args,dispatch,now,binding=binding)''', 1)
            .replace(dispatch, '''    if binding and binding.native_text != text:
        args = {**args, "text": binding.native_text}
    out = call(toolbox,name,args)
    if not isinstance(out,dict) or not out.get("ok"):''', 1)
            .replace(relay, '''    def current_reply(mind,args):
        from checkout_runtime_binding import configured_binding
        event = mind.pending.get(str(args.get("to")))
        now = agent_kit.time.time()
        binding = getattr(event, "checkout_binding", None)
        if event is not None and event.kind == "a2a" and binding is None:
            raw = event.text.partition("\\n(your handler tool")[0]
            binding = configured_binding(mind.toolbox,mind.toolbox.handler("a2a"),
                                         {"task_id":event.task,"text":raw,"history":event.history},int(now))
            event.checkout_binding = binding
        return guarded_reply(mind,args,previous_reply,now,previous_call,binding=binding)
    agent_kit.Mind.reply=current_reply''', 1))

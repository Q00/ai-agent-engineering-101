"""JSON boundary for shop-owned negotiation state inside a forged adapter."""

from base64 import urlsafe_b64decode
from dataclasses import asdict, fields, replace
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from .aftercare import ReturnEvidence, claim_warranty_refund, record_goodwill_checkout, refund_campaign_ready, return_plan
from .campaign import campaign_post, campaign_terms, clearance_price, eligible_campaign_units, record_campaign_price, register_campaign_batch
from .competition import comparable_prices, current_retail_prices, verified_unit_costs
from .direct_checkout import (
    MULTI_ITEM, accepted_offer_id, explicitly_buys_at_price, prepare_offer, prior_shop_offer, process_accepted_offer,
    requested_stock_sku, stock_price,
)
from .negotiation import Stock, Turn, negotiate
from .opportunity import REQUEST_TTL, Shelf, public_opportunity_inputs, record_unfilled_request, shortlist, unfilled_requests
from .policy import Item, Lot, Market, Supply
from .presence import SHOPPING_QUESTION, PublicItem, availability_reply, current_items, demand_hints
from .social import linked_market_facts
from .store import Conflict, Store, busy_error, json_text
from .village import DemandWindow, choose_contextual_supply, public_context, record_window


STATE = Path(".runtime") / "negotiation" / "state.sqlite3"


def input_fields():
    """Let a forged test inspect the contract before attempting a real call."""
    return {
        "packet": ["market", "stock", "turn", "now"],
        **{name: [field.name for field in fields(model)] for name, model in (
            ("market", Market), ("stock", Stock), ("turn", Turn), ("catalog_item", Item), ("lot", Lot),
        )},
    }


def fixture_packet():
    """A complete mock input for a kit.testing branch; never use as live stock."""
    return {
        "now": 105,
        "turn": {"session": "local-fixture", "event": "fixture-request", "kind": "request", "product": "비빔밥"},
        "market": {"epoch": "local-fixture", "observed_at": 100, "valid_until": 200, "closes_at": 300,
                   "fee_bps": 100, "fixed_fee": 210, "cash": 10000, "committed_cash": 0, "cash_reserve": 1000},
        "stock": {"catalog": [], "lots": [], "prices": {}, "hold_values": {}, "evidence_ids": ["fixture-inventory"],
                  "policy_version": "fixture-v1", "observed_at": 100, "valid_until": 180},
    }


def prepare_store():
    """The forged adapter must declare write access to .runtime/negotiation."""
    path = Path.cwd() / STATE
    # Use the official runner's guarded open before SQLite opens the same file.
    try:
        marker = open(path, "ab")
    except FileNotFoundError:
        path.parent.mkdir(parents=True, exist_ok=True)
        marker = open(path, "ab")
    marker.close()
    store = Store(path)
    if not store.initialized():
        store.initialize()
    return store


def local_turn(packet):
    """The adapter supplies normalized current stock, market rules and one turn."""
    stock = dict(packet["stock"])
    stock["catalog"] = tuple(Item(**item) for item in stock["catalog"])
    stock["lots"] = tuple(Lot(**lot) for lot in stock["lots"])
    stock["evidence_ids"] = tuple(stock["evidence_ids"])
    return negotiate(prepare_store(), Turn(**packet["turn"]), Market(**packet["market"]),
                     packet["now"], Stock(**stock))


def checkout_payload(operation_id, now):
    """Claim signing once, replay the stored JWT, or reconcile an uncertain attempt."""
    store = prepare_store()
    jwt = store.checkout_delivery(operation_id)
    if jwt:
        return {"action": "reuse", "checkout_jwt": jwt}
    if store.pending(operation_id, now):
        return {"action": "sign_once"}
    return {"action": "reconcile"}


def checkout_claims(decision, live_unit, *, shop, shop_url, now, warranty_hours=0):
    """Build the official unsigned claims for one accepted and rechecked stock unit."""
    if decision.get("action") != "reserve_then_checkout":
        raise ValueError("an accepted reservation is required")
    offer, line = decision["offer"], decision["checkout"]
    expiry, grade = live_unit.get("expires_at"), live_unit.get("grade")
    if (live_unit.get("unit") != line["unit"] or live_unit.get("sku") != offer["sku"]
            or grade not in {"A", "B", "C"} or now >= offer["expires_at"]
            or (expiry is not None and now >= expiry) or type(line["price"]) is not int or line["price"] < 1):
        raise ValueError("the accepted unit or price must be rechecked")
    checkout = {"id": decision["request_ref"], "task": decision["operation_id"], "shop": shop,
                "shop_url": shop_url, "item": offer["sku"], "unit": line["unit"], "price": line["price"],
                "currency": "credits", "iat": now, "claim": grade}
    if isinstance(live_unit.get("cert"), dict):
        checkout["cert"] = live_unit["cert"]
    if (type(warranty_hours) not in (int, float) or not 0 <= warranty_hours <= 72
            or warranty_hours > 0 and live_unit.get("kind") != "goods"):
        raise ValueError("warranty must match an approved goods offer and the market limit")
    if warranty_hours > 0:
        checkout["warranty_hours"] = warranty_hours
    return checkout


def remember_checkout(operation_id, checkout_jwt):
    return prepare_store().save_checkout_delivery(operation_id, checkout_jwt)


def record_verified_settlement(*, epoch, session, operation_id, receipt, cash_delta, confirmed_at, verified_buyer=None):
    """Use only receipts and payer identity verified by the market adapter."""
    store = prepare_store()
    if operation_id.startswith(("campaign:", "direct:")):
        if not store.is_direct_stock_sale(epoch, session, operation_id):
            raise Conflict("settlement does not match the signed stock checkout")
        return store.complete(operation_id, receipt, cash_delta, confirmed_at)
    if not store.is_negotiated_sale(epoch, session, operation_id):
        raise Conflict("settlement does not match the negotiation and operation")
    store.complete(operation_id, receipt, cash_delta, confirmed_at)
    return store.settle_negotiation(epoch, session, receipt, verified_buyer)


def record_observed_demand(*, epoch, sku, start, end, village, observed_at, recorded_at,
                           qualified, offered, settled, fully_observed):
    """Append one deduplicated, mature observation from an official reader."""
    context = public_context(village, observed_at)
    if context is None:
        return False
    window = DemandWindow(start, end, context, qualified, offered, settled, fully_observed)
    return record_window(prepare_store(), epoch, sku, window, recorded_at)


def local_restock(packet):
    """Judge real quotes using observed village context and the existing cash gate."""
    stamp = packet.get("village_observed_at")
    context = public_context(packet.get("village"), stamp)
    market = Market(**packet["market"])
    quotes = [Supply(**row) for row in packet["quotes"][:5]]
    selected, evidence = choose_contextual_supply(
        prepare_store(), market, packet["now"], quotes, context,
        max_units=packet.get("max_units", 10), max_cash_loss=packet.get("max_cash_loss", 0),
    )
    return {"quote_id": selected.quote_id if selected else None,
            "evidence": {key: asdict(value) for key, value in evidence.items()}}


def public_market_signals(posts, ledger, catalog, *, round_number, now):
    """Keep public requests and independently verified transaction references distinct."""
    scope = {"round_number": round_number, "now": now}
    items = [Item(**row) for row in catalog]
    return {"wanted": [asdict(hint) for hint in demand_hints(posts, items, **scope)],
            "ledger_refs": [asdict(fact) for fact in linked_market_facts(posts, ledger, **scope)]}


def local_purchase_request(packet):
    """Use only explicitly confirmed buyer terms and an unambiguous catalog match."""
    return record_unfilled_request(prepare_store(), **packet)


def local_requested_stock(packet):
    """Serve a confirmed request if stocked, otherwise shortlist it ahead of the next window."""
    market = Market(**packet["market"])
    store = prepare_store()
    shelves = [Shelf(**row) for row in packet["shelves"][:20]]
    now = packet["now"]
    inquiries = [signal for sku in {row.sku for row in shelves} for signal in unfilled_requests(store, market.epoch, sku, now)]
    public = packet.get("public_market")
    sales, peer_stock = (), ()
    if isinstance(public, dict) and public.get("round") == 4:
        sales, peer_stock = public_opportunity_inputs(ledger=public.get("ledger"), shops=public.get("shops"),
                                                     skus=(row.sku for row in shelves), epoch=market.epoch,
                                                     own_shop=packet["own_shop"], observed_at=public.get("observed_at"), now=now)
    return [asdict(row) for row in shortlist(market=market, own_shop=packet["own_shop"], now=now,
                                            first_supply_ready_at=packet["first_supply_ready_at"], shelves=shelves,
                                            inquiries=inquiries, public_sales=sales, peer_stock=peer_stock,
                                            demand_age=REQUEST_TTL)]


def local_return(packet):
    """The official adapter must obtain original payment and defect evidence independently."""
    evidence = ReturnEvidence(**packet["evidence"])
    store = None
    if evidence.checkout_id or packet.get("claim"):
        store = prepare_store()
    if store is not None and evidence.checkout_id:
        promise = store.observation(packet["epoch"], "goodwill_checkout", evidence.checkout_id, packet["now"])
        evidence = replace(evidence, goodwill_promised=bool(promise and promise["price"] == evidence.price))
    elif evidence.goodwill_promised:
        evidence = replace(evidence, goodwill_promised=False)
    if not packet.get("claim"):
        return asdict(return_plan(evidence, now=packet["now"]))
    return claim_warranty_refund(store, evidence, epoch=packet["epoch"], wallet=packet["wallet"],
                                 now=packet["now"], spendable_credits=packet["spendable_credits"])


def local_campaign_post(packet):
    """Build a bounded promotion from registered sale conditions and verified inventory."""
    info = dict(packet)
    market, kind, now = Market(**info.pop("market")), info.pop("kind"), info.pop("now")
    guarantee = info.pop("refund_readiness", None)
    inventory, observed_at = info.pop("inventory", None), info.pop("inventory_observed_at", None)
    items = [PublicItem(**row) for row in info.pop("items")[:20]]
    if not market.current(now):
        return None
    if kind in {"clearance", "flash", "special"}:
        store = prepare_store()
        active = campaign_terms(store, market.epoch, [item.sku for item in items], now)
        if not active:
            return None
        info["live_prices"] = {sku: entry["price"] for sku, entry in active.items()}
        info["valid_until"] = min(info["valid_until"], *(entry["valid_until"] for entry in active.values()))
        checked_items = []
        for item in items:
            entry = active.get(item.sku, {})
            bound = set(entry.get("unit_ids", ()))
            if not bound:
                if kind != "flash":
                    checked_items.append(item)
                continue
            if type(observed_at) is not int:
                continue
            units = eligible_campaign_units(store, market, sku=item.sku, price=entry["price"], inventory=inventory,
                                            observed_at=observed_at, now=now, valid_until=info["valid_until"],
                                            comparison=entry.get("comparison"), unit_costs=entry.get("unit_costs"))
            units = [row for row in units if row["unit"] in bound]
            if len(units) < (2 if kind == "flash" else 1):
                continue
            grades = {row["grade"] for row in units}
            checked_items.append(replace(item, quantity=len(units), grade=next(iter(grades)) if len(grades) == 1 else None))
        items = checked_items
    refund_ready = False
    if guarantee:
        prices = info.get("live_prices") or {}
        offer_prices = [prices.get(item.sku, item.price) * item.quantity for item in current_items(items, now)
                        if type(prices.get(item.sku, item.price)) is int]
        readiness = dict(guarantee, new_offer_prices=offer_prices, last_sale_at=info["valid_until"])
        refund_ready = refund_campaign_ready(market, now=now, **readiness)
    return campaign_post(kind, items, now, refund_ready=refund_ready, **info)


def local_clearance(packet):
    terms = dict(packet)
    return clearance_price(Market(**terms.pop("market")), **terms)


def local_goodwill_promise(packet):
    """Call only for a signed checkout covered by the published, funded policy."""
    terms = dict(packet)
    store = prepare_store()
    jwt = store.checkout_delivery(terms.pop("operation_id"))
    if not jwt:
        return False
    try:
        _, encoded, _ = jwt.split(".")
        payload = json.loads(urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)))
    except (ValueError, UnicodeError):
        return False
    if not isinstance(payload, dict) or (payload.get("id"), payload.get("price")) != (terms["checkout_id"], terms["price"]):
        return False
    return record_goodwill_checkout(store, **terms)


def local_campaign_prices(packet):
    return {sku: entry["price"] for sku, entry in campaign_terms(prepare_store(), **packet).items()}


def local_campaign_price(packet):
    terms = dict(packet)
    return record_campaign_price(prepare_store(), Market(**terms.pop("market")), **terms)


def local_campaign_batch(packet):
    terms = dict(packet)
    return register_campaign_batch(prepare_store(), Market(**terms.pop("market")), **terms)


def local_conversion_campaign(packet):
    """Register one margin-checked launch offer in the same store checkout reads."""
    normalized = local_direct_market(packet)
    now, sku, card_url = (packet.get(key) for key in ("now", "sku", "card_url"))
    if (normalized is None or type(now) is not int or not isinstance(sku, str) or not sku.isalnum()
            or not isinstance(card_url, str) or not card_url.startswith("https://")):
        return {"action": "verify_inventory"}
    inventory, observed = packet["inventory"], packet["observed_at"]
    units = inventory.get("units")
    rows = [row for row in units if isinstance(row, dict) and row.get("sku") == sku] if isinstance(units, list) else []
    prices = {row["list_price"] for row in rows if type(row.get("list_price")) is int and row["list_price"] > 0}
    if len(prices) != 1:
        return {"action": "verify_prices"}
    regular = prices.pop()
    price = (95 * regular + 99) // 100
    store = prepare_store()
    end = now + 20 * 60
    event = f"conversion:{sku}:{now}"
    active = campaign_terms(store, normalized["epoch"], [sku], now).get(sku)
    if active:
        if not active["event_ref"].startswith(f"conversion:{sku}:") or active["price"] != price:
            return {"action": "campaign_active", "price": active["price"], "valid_until": active["valid_until"]}
        event, end = active["event_ref"], active["valid_until"]
    market = replace(Market(**normalized), closes_at=end)
    result = register_campaign_batch(store, market, sku=sku, price=price, inventory=inventory,
                                     observed_at=observed, now=now, valid_until=end, event_ref=event)
    if result["action"] not in {"ready", "already_registered"}:
        return result
    if result["available"] < 2:
        return {**result, "action": "needs_more_stock"}
    name = next((row["name"] for row in rows if isinstance(row.get("name"), str) and row["name"].strip()), sku)
    item = PublicItem(sku, name, result["available"], observed, observed + 30, event, regular)
    draft = campaign_post("flash", [item], now, card_url=card_url, event_ref=event, sale_active=True,
                           valid_until=end, live_prices={sku: price})
    if draft is None:
        return {"action": "campaign_active", "price": price, "valid_until": end}
    return {**result, "action": "ready", "post": draft}


def local_competitive_campaign(packet):
    """Preview a verified low-price offer, or persist one offer for checkout and the forum."""
    market_data = local_direct_market(packet)
    now, shop, card_url = (packet.get(key) for key in ("now", "shop", "card_url"))
    if (market_data is None or type(now) is not int or not isinstance(shop, str) or not shop
            or not isinstance(card_url, str) or not card_url.startswith("https://")):
        return {"action": "verify_inventory"}
    inventory, observed = packet["inventory"], packet["observed_at"]
    if not isinstance(inventory.get("units"), list):
        return {"action": "verify_inventory"}
    rows = [row for row in inventory["units"] if isinstance(row, dict) and isinstance(row.get("sku"), str)
            and row["sku"].isalnum() and isinstance(row.get("name"), str) and row["name"].strip()
            and type(row.get("list_price")) is int and row["list_price"] > 0]
    names = {row["sku"]: row["name"] for row in rows}
    prices = {row["sku"]: row["list_price"] for row in rows}
    requested = packet.get("sku")
    if requested is not None:
        if not isinstance(requested, str) or requested not in names:
            return {"action": "sku_unavailable"}
        names = {requested: names[requested]}
    store = prepare_store()
    active = campaign_terms(store, market_data["epoch"], names, now)
    facts = packet.get("ledger")
    shops = packet.get("shops")
    supply = packet.get("supply_ledger", facts)
    posts = packet.get("posts")
    posts = [post for post in posts[:100] if isinstance(post, dict)] if isinstance(posts, list) else []
    wanted = demand_hints(posts, [Item(sku, (name,), "") for sku, name in names.items()], round_number=4, now=now) \
        if posts else ()
    rival_posts = [post for post in posts if isinstance(post, dict) and post.get("role") == "shop"
                   and post.get("round") == 4 and post.get("author") != shop
                   and isinstance(post.get("text"), str) and type(post.get("id")) is int
                   and type(post.get("ts")) in (int, float) and 0 <= now - post["ts"] <= 1800]
    options, observations = [], {}
    for sku in names:
        term = active.get(sku)
        if term and not term.get("comparison"):
            observations[sku] = "other_campaign_active"
            continue
        comparisons = ({term["comparison"]["grade"]: term["comparison"]} if term
                       else comparable_prices(facts, shops, shop, now, sku))
        if not comparisons:
            observations[sku] = "no_comparable_prices"
            continue
        end = term["valid_until"] if term else now + 20 * 60
        market = replace(Market(**market_data), closes_at=end)
        costs = term["unit_costs"] if term else verified_unit_costs(
            supply, rows, shop=shop, sku=sku, now=now, extra_per_unit=packet.get("extra_per_unit", 0),
        )
        for grade, comparison in comparisons.items():
            price = term["price"] if term else min(prices[sku], comparison["lowest"]) - 1
            eligible = eligible_campaign_units(
                store, market, sku=sku, price=price, inventory=inventory, observed_at=observed, now=now,
                valid_until=end, comparison=comparison, unit_costs=costs,
            )
            if term:
                eligible = tuple(row for row in eligible if row["unit"] in term["unit_ids"])
            if len(eligible) >= 2:
                gap = sum(hint.sku == sku for hint in wanted)
                deadline = eligible[0].get("expires_at") or float("inf")
                margin = market.net_sale(price) - max(costs[row["unit"]] for row in eligible)
                options.append(((-gap, deadline, -comparison["sample"], -margin, sku, grade),
                                sku, market, comparison, costs, price, len(eligible)))
        observations[sku] = {"comparables": comparisons, "costed_units": len(costs)}
    if not options:
        return {"action": "no_competitive_batch", "observations": observations}
    _, sku, market, comparison, costs, price, units = min(options, key=lambda option: option[0])
    grade, end = comparison["grade"], market.closes_at
    summary = {"sku": sku, "grade": grade, "price": price, "available": units, "valid_until": end,
               "comparison": comparison, "buyer_request_refs": [hint.post_id for hint in wanted if hint.sku == sku],
               "rival_notice_ids": [post["id"] for post in rival_posts if sku.casefold() in post["text"].casefold()][:5]}
    if packet.get("activate") is not True:
        return {"action": "preview", **summary}
    event = active[sku]["event_ref"] if sku in active else f"competitive:{sku}:{grade}:{now}"
    stored = register_campaign_batch(store, market, sku=sku, price=price, inventory=inventory, observed_at=observed,
                                     now=now, valid_until=end, event_ref=event, comparison=comparison, unit_costs=costs)
    if stored["action"] not in {"ready", "already_registered"} or stored["available"] < 2:
        return {"action": stored["action"], **summary, "available": stored.get("available", 0)}
    item = PublicItem(sku, names[sku], stored["available"], observed, observed + 30, event, prices[sku], grade)
    draft = campaign_post("flash", [item], now, card_url=card_url, event_ref=event, sale_active=True,
                          valid_until=end, live_prices={sku: price})
    return {"action": "ready", **summary, "post": draft} if draft else {"action": "refresh_inventory"}


def local_campaign_availability(packet):
    inventory, now = packet["inventory"], packet["now"]
    units = [row for row in inventory.get("units", ()) if isinstance(row, dict) and isinstance(row.get("unit"), str)]
    store = prepare_store()
    active = campaign_terms(store, packet["epoch"], [row["sku"] for row in units if isinstance(row.get("sku"), str)], now)
    market = Market(**packet["market"]) if "market" in packet else None
    retail = current_retail_prices(store, packet["epoch"], now, market=market, rows=units)
    prices = {row["unit"]: stock_price(row, active.get(row.get("sku")), retail)[0] for row in units
              if type(row.get("list_price")) is int and type(row.get("cost")) is int}
    reserved = set(store.reserved_units(tuple(row["unit"] for row in units))) if units else set()
    reserved.update(unit for unit, price in prices.items() if price is None)
    return availability_reply(inventory, packet["text"], now, reserved_units=reserved, unit_prices=prices)


def local_public_prices(inventory, now):
    """Expose only current, unreserved units covered by the same registered checkout price."""
    if not isinstance(inventory, dict) or inventory.get("round") != 4 or not isinstance(inventory.get("units"), list):
        return []
    units = [row for row in inventory["units"] if isinstance(row, dict) and isinstance(row.get("unit"), str)
             and isinstance(row.get("sku"), str)]
    store = prepare_store()
    live = campaign_terms(store, "4", {row["sku"] for row in units}, now)
    reserved = set(store.reserved_units(tuple(row["unit"] for row in units)))
    visible = []
    for sku, term in live.items():
        comparison = term.get("comparison")
        if not comparison:
            continue
        grade = comparison["grade"]
        bound = set(term["unit_ids"])
        if any(row["sku"] == sku and row["unit"] in bound and row["unit"] not in reserved
               and row.get("grade") == grade and (row.get("expires_at") is None or
                   type(row["expires_at"]) in (int, float) and row["expires_at"] > now)
               for row in units):
            visible.append({"sku": sku, "grade": grade, "price": term["price"], "valid_until": term["valid_until"]})
    return sorted(visible, key=lambda offer: (offer["valid_until"], offer["sku"]))


def local_campaign_accept(packet):
    """Select a different verified unit for each accepted buyer checkout."""
    market, now = Market(**packet["market"]), packet["now"]
    sku, session, offer_id = (packet.get(key) for key in ("sku", "session", "offer_id"))
    if packet.get("explicit_acceptance") is not True or not all(isinstance(value, str) and value for value in (sku, session, offer_id)):
        return {"action": "confirm_offer"}
    store = prepare_store()
    term = campaign_terms(store, market.epoch, [sku], now).get(sku)
    if not term or term["price"] != packet.get("accepted_price"):
        return {"action": "refresh_offer"}
    deadline = min(term["valid_until"], packet["offer_expires_at"], market.valid_until, now + 45)
    live = eligible_campaign_units(store, market, sku=sku, price=term["price"], inventory=packet["inventory"],
                                   observed_at=packet["inventory_observed_at"], now=now, valid_until=deadline,
                                   exclude_reserved=False, comparison=term.get("comparison"),
                                   unit_costs=term.get("unit_costs"))
    bound = set(term.get("unit_ids", ()))
    lots = {row["unit"]: row for row in live if row["unit"] in bound and row["grade"] in packet.get("grades", ("A", "B", "C"))}
    op_id = "campaign:" + sha256(json_text((market.epoch, session, offer_id)).encode("utf-8")).hexdigest()
    ref = sha256(json_text((sku, term.get("event_ref"), term["price"])).encode("utf-8")).hexdigest() + op_id[-16:]
    try:
        state, unit, expiry = store.reserve_first_unit(op_id, market.epoch, session, ref, tuple(lots), deadline, now)
    except sqlite3.OperationalError as error:
        if busy_error(error):
            return {"action": "refresh_offer"}
        raise
    if state == "pending":
        saved = store.checkout_delivery(op_id)
        return {"action": "reuse", "checkout_jwt": saved} if saved else {"action": "reconcile", "operation_id": op_id}
    if state != "reserved" or unit not in lots or expiry <= now:
        return {"action": state if state in {"sold_out", "settled"} else "refresh_offer"}
    decision = {"action": "reserve_then_checkout", "operation_id": op_id, "request_ref": ref,
                "offer": {"sku": sku, "expires_at": expiry}, "checkout": {"unit": unit, "price": term["price"]}}
    return {**decision, "claims": checkout_claims(decision, lots[unit], shop=packet["shop"], shop_url=packet["shop_url"], now=now)}


def local_direct_market(packet):
    """Normalize official inventory and chain reads for a short-lived sales check."""
    inventory, chain, stamp = packet.get("inventory"), packet.get("chain"), packet.get("observed_at")
    if (not isinstance(inventory, dict) or inventory.get("round") != 4
            or not isinstance(chain, dict) or chain.get("from_round") != 4
            or type(stamp) is not int or stamp < 0):
        return None
    bps, network = chain.get("market_fee_bps"), chain.get("network_fee_credits")
    cash = inventory.get("balance", 0)  # A projected sale inventory need not include wallet balances.
    if (type(bps) is not int or not 0 <= bps <= 10_000 or type(network) is not int or network < 0 or network % 2
            or type(cash) is not int or cash < 0):
        return None
    # This horizon expires the sales observation. It does not describe the market's closing time.
    return asdict(Market("4", stamp, stamp + 15, stamp + 180, bps, network // 2, cash, 0, 0))


def local_direct_offer(packet):
    data = dict(packet)
    data.pop("chain", None)  # Some adapters keep the official chain response alongside the normalized market.
    try:
        market = Market(**data.pop("market", None))
    except TypeError:
        return {"defer": True}
    result = prepare_offer(prepare_store(), market, **data)
    if not result:
        return {"defer": True}
    return {"reply": f"{result['name']} ({result['sku']}) {result['grade']}등급 한 묶음은 {result['price']:,} credits입니다. "
                     "이 조건으로 구매하시려면 같은 대화에서 구매를 수락해 주세요.",
            "data": result, "state": "input_required"}


def local_direct_accept(packet, sign):
    data = dict(packet)
    data.pop("chain", None)
    prior = data.pop("prior_offer_id", None)
    offer = data.pop("offer_terms", None)
    if "history" in data:
        offer = prior_shop_offer(data.pop("history"))
        if offer is None:
            return {"defer": True}
        prior = offer["offer_id"]
    offer_id = accepted_offer_id(data.pop("data", None), data.pop("text", None), prior, offer)
    if not offer_id:
        return {"defer": True}
    try:
        market = Market(**data.pop("market", None))
    except TypeError:
        return {"defer": True}
    decision = process_accepted_offer(prepare_store(), market, offer_id=offer_id, sign=sign,
                                      build_claims=checkout_claims, **data)
    if decision["action"] == "checkout_ready":
        return {"reply": "수락하신 조건의 checkout을 발급했습니다. 이 checkout으로 결제를 진행해 주세요.",
                "data": {"checkout_jwt": decision["checkout_jwt"]}, "state": "input_required"}
    if decision["action"] == "sold_out":
        return {"reply": "수락하신 조건의 재고가 방금 소진됐습니다. 다른 등급이나 상품을 확인해 드릴 수 있습니다.",
                "state": "input_required"}
    if decision["action"] == "reconcile":
        return {"reply": "앞서 발급된 checkout을 확인하고 있습니다. 이 대화에서 이어서 확인해 주세요.", "state": "input_required"}
    return {"defer": True}


def local_stock_a2a(request, sign):
    """Route live stock requests and acceptance through one checked signing path."""
    args = request["args"]
    text, data = args.get("text"), args.get("data")
    if isinstance(text, str) and any(word in text.casefold() for word in
                                     ("환불", "파손", "깨짐", "반품", "refund", "damage", "broken")):
        return {"reply": "파손·환불 확인을 위해 원래 주문 번호와 결제 거래 해시를 보내 주세요.",
                "state": "input_required"}
    session, history = args.get("task_id"), args.get("history")
    if not isinstance(session, str) or not session:
        return {"defer": True}
    inventory = request["inventory"]
    packet = {key: request[key] for key in ("inventory", "chain", "observed_at")}
    market = local_direct_market(packet)
    if market is None:
        return {"defer": True}
    packet.update(market=market, now=request["now"], session=session)
    prior = prior_shop_offer(history)
    prior_id = prior["offer_id"] if prior else None
    if (isinstance(data, dict) and data.get("type") == "accept_offer") or accepted_offer_id(None, text, prior_id, prior):
        outcome = local_direct_accept(dict(packet, history=history, data=data, text=text,
                                           shop=request["shop"], shop_url=request["shop_url"]), sign)
        if not outcome.get("defer"):
            return outcome
        if prior:
            refreshed = local_direct_offer(dict(packet, sku=prior["sku"]))
            if not refreshed.get("defer"):
                return refreshed
        return {"reply": "현재 결제 가능한 제안을 확인하지 못했습니다. 구매하실 상품명이나 SKU를 다시 알려 주세요.",
                "state": "input_required"}
    units = inventory.get("units")
    sku = requested_stock_sku(text, data, units) if isinstance(units, list) else None
    if sku is None:
        if (prior is None and isinstance(units, list) and isinstance(text, str)
                and SHOPPING_QUESTION.search(text) and not MULTI_ITEM.search(text)
                and not (isinstance(data, dict) and any(key in data for key in ("quantity", "qty")))):
            return {"reply": "문의 조건과 일치하는 상품을 현재 재고에서 확인하지 못했습니다. "
                             "입고가 필요하시면 같은 대화에서 상품명 또는 SKU와 필요한 수량·총예산·시각을 알려 주세요.",
                    "state": "input_required"}
        return {"defer": True}
    proposal = local_direct_offer(dict(packet, sku=sku))
    offer = proposal.get("data")
    if not offer:
        return {"reply": "이 상품은 지금 결제 가능한 가격을 확인하지 못했습니다. 다른 상품이나 등급을 확인해 드릴 수 있습니다.",
                "state": "input_required"}
    if prior is None and offer and explicitly_buys_at_price(text, offer):
        checkout = local_direct_accept(dict(packet, data=None, text=text, prior_offer_id=offer["offer_id"],
                                            offer_terms=offer, shop=request["shop"], shop_url=request["shop_url"]), sign)
        if not checkout.get("defer"):
            return checkout
    return proposal

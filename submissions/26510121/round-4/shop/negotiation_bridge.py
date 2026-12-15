"""JSON boundary for shop-owned negotiation state inside a forged adapter."""

from base64 import urlsafe_b64decode, urlsafe_b64encode
from dataclasses import asdict, fields, replace
from datetime import datetime
from hashlib import sha256
import json
import os
import time
import re
from pathlib import Path
import sqlite3

from .aftercare import ReturnEvidence, claim_warranty_refund, record_goodwill_checkout, refund_campaign_ready, return_plan, review_draft
from .campaign import campaign_post, campaign_terms, clearance_price, eligible_campaign_units, record_campaign_price, register_campaign_batch
from .competition import RETAIL_SNAPSHOT_SECONDS, comparable_prices, current_retail_prices, refresh_retail_prices, verified_unit_costs
from .direct_checkout import (
    MULTI_ITEM, PACK_SPEC, PRODUCT_ALIASES, PRODUCT_BRANDS, SKU_PATTERN, UNIT_SPEC, accepted_offer_id, checkout_retry_requested, explicitly_buys_at_price, mentions_acceptance,
    persisted_offer, prepare_offer, prior_shop_offer, process_accepted_offer, requested_constraints,
    pays, requested_stock_sku, retry_stock_checkout, sellable_prices, stock_price,
)
from . import lexicon, live
from .assortment import promise_allowed
from .forum_outreach import verified_forum_contact
from .negotiation import Stock, Turn, negotiate
from .opportunity import REQUEST_TTL, Shelf, public_opportunity_inputs, record_unfilled_request, shortlist, unfilled_requests
from .policy import Item, Lot, Market, Supply, normalize
from .presence import GENERAL_STOCK, KST, SHOPPING_QUESTION, PublicItem, availability_reply, current_items, demand_hints
from .social import linked_market_facts
from .store import Conflict, Store, busy_error, json_text
from .village import DemandWindow, choose_contextual_supply, public_context, record_window


STATE = Path(".runtime") / "negotiation" / "state.sqlite3"
REGULARS = Path(".runtime") / "negotiation" / "regulars.json"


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
    store = prepare_store()
    facts = packet.get("ledger")
    shops = packet.get("shops")
    supply = packet.get("supply_ledger", facts)
    if 0 <= now - observed <= 15 and isinstance(facts, list) and isinstance(supply, list) and isinstance(shops, (dict, list)):
        refresh_retail_prices(store, Market(**market_data), rows=rows, sales=facts, shops=shops,
                              supply=supply, own_shop=shop, now=now)
    requested = packet.get("sku")
    if requested is not None:
        if not isinstance(requested, str) or requested not in names:
            return {"action": "sku_unavailable"}
        names = {requested: names[requested]}
    active = campaign_terms(store, market_data["epoch"], names, now)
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
                                sku, market, comparison, costs, price, len(eligible), margin))
        observations[sku] = {"comparables": comparisons, "costed_units": len(costs)}
    if not options:
        return {"action": "no_competitive_batch", "observations": observations}
    _, sku, market, comparison, costs, price, units, margin = min(options, key=lambda option: option[0])
    grade, end = comparison["grade"], market.closes_at
    summary = {"sku": sku, "grade": grade, "price": price, "available": units, "valid_until": end,
               "verified_min_unit_margin": margin,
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


def public_card_units(inventory, now):
    """Match a public stock listing to the units the local checkout can reserve."""
    if not isinstance(inventory, dict) or inventory.get("round") != 4 or not isinstance(inventory.get("units"), list):
        raise ValueError("current Round 4 inventory units required")
    rows = [u for u in inventory["units"] if isinstance(u, dict) and isinstance(u.get("unit"), str)
            and isinstance(u.get("name"), str) and isinstance(u.get("sku"), str)
            and u.get("grade") in ("A", "B", "C") and (u.get("expires_at") is None or
            type(u["expires_at"]) in (int, float) and u["expires_at"] > now)]
    reserved = set(prepare_store().reserved_units(tuple(u["unit"] for u in rows)))
    return [u for u in rows if u["unit"] not in reserved]


def local_public_prices(inventory, now):
    """Expose only current, unreserved units covered by the same registered checkout price."""
    if not isinstance(inventory, dict) or inventory.get("round") != 4 or not isinstance(inventory.get("units"), list):
        return []
    units = [row for row in inventory["units"] if isinstance(row, dict) and isinstance(row.get("unit"), str)
             and isinstance(row.get("sku"), str)]
    store = prepare_store()
    live = campaign_terms(store, "4", {row["sku"] for row in units}, now)
    reserved = set(store.reserved_units(tuple(row["unit"] for row in units)))
    visible = {}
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
            visible[(sku, grade)] = {"sku": sku, "grade": grade, "price": term["price"],
                                     "valid_until": term["valid_until"]}
            if term["event_ref"].startswith("assortment:"):
                visible[(sku, grade)]["retail"] = True
    evidence = store.memory("4", "public_retail_evidence", now, RETAIL_SNAPSHOT_SECONDS, limit=1)
    if evidence:
        rules = evidence[0]["body"].get("chain")
        market = local_direct_market({"inventory": inventory, "chain": rules, "observed_at": now})
        if market:
            market = Market(**market)
            retail = current_retail_prices(store, "4", now, market=market, rows=units)
            price_limit = min(now + 180, evidence[0]["observed_at"] + RETAIL_SNAPSHOT_SECONDS)
            for row in units:
                sku, unit, grade, expiry = row["sku"], row["unit"], row.get("grade"), row.get("expires_at")
                key = (sku, grade)
                if (unit in reserved or grade not in ("A", "B", "C") or key in visible and "retail" not in visible[key]
                        or expiry is not None and (type(expiry) not in (int, float) or expiry <= now)):
                    continue
                terms = retail.get(unit)
                if not terms or terms["sku"] != sku or terms["grade"] != grade or type(row.get("cost")) is not int:
                    continue
                price = terms["price"]
                expiry = min(price_limit, int(expiry)) if expiry is not None else price_limit
                if (type(price) is int and price > 0 and expiry > now and type(row.get("list_price")) is int
                        and price < row["list_price"] and market.net_sale(price) > max(row["cost"], terms["cost"])
                        and (key not in visible or price < visible[key]["price"])):
                    visible[key] = {"sku": sku, "grade": grade, "price": price, "valid_until": expiry, "retail": True}
    # Every other sellable unit shows the same list-anchored price the first answer will charge.
    rules = (evidence[0]["body"].get("chain") if evidence else None) or DEFAULT_CHAIN
    basis = local_direct_market({"inventory": dict(inventory, balance=inventory.get("balance") or 0),
                                 "chain": rules, "observed_at": now})
    if basis:
        basis = Market(**basis)
        for row in units:
            key = (row["sku"], row.get("grade"))
            expiry = row.get("expires_at")
            if (key in visible or row["unit"] in reserved or row.get("grade") not in ("A", "B", "C")
                    or type(row.get("cost")) is not int or type(row.get("list_price")) is not int
                    or expiry is not None and (type(expiry) not in (int, float) or expiry <= now)):
                continue
            price, kind, cost = stock_price(row, None, {}, market=basis, now=now)
            if type(price) is int and pays(basis, price, cost, kind):
                visible[key] = {"sku": row["sku"], "grade": row["grade"], "price": price,
                                "valid_until": min(now + 600, int(expiry)) if expiry else now + 600, "retail": True}
    return sorted(visible.values(), key=lambda offer: (bool(offer.get("retail")), offer["valid_until"], offer["sku"]))


DEFAULT_CHAIN = {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420}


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
    cash = inventory.get("balance")
    if cash is None:
        # The official inventory may still have certified stock during a wallet RPC outage.
        # Selling and signing a checkout require no shop wallet spend.
        cash = 0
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
    return {"reply": _stock_offer_text(result), "data": result, "state": "input_required"}


def _stock_offer_text(offer):
    expiry = offer.get("expires_at")
    expiry_note = f" 소비기한 {datetime.fromtimestamp(expiry, KST):%m-%d %H:%M KST}." if expiry else ""
    return (f"{offer['name']} ({offer['sku']}) {offer['grade']}등급 한 묶음은 {offer['price']:,} credits입니다."
            f"{expiry_note} 이 조건으로 구매하시면 ‘이 가격으로 결제서 보내주세요’라고 답해 주세요.")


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
        return _checkout_reply(decision["checkout_jwt"], data["shop"])
    if decision["action"] == "sold_out":
        return {"reply": "수락하신 조건의 재고가 방금 소진됐습니다. 다른 등급이나 상품을 확인해 드릴 수 있습니다.",
                "state": "input_required"}
    if decision["action"] == "reconcile":
        return {"reply": "앞서 발급된 checkout을 확인하고 있습니다. 이 대화에서 이어서 확인해 주세요.", "state": "input_required"}
    return {"defer": True}


def _checkout_reply(token, shop, *, reused=False):
    step = json.dumps({"agent": shop}, ensure_ascii=False, separators=(",", ":"))
    prefix = "기존 서명 결제서를 다시 첨부했습니다." if reused else "수락하신 조건으로 결제서를 발급했습니다."
    return {"reply": f"{prefix} buy에 {step}만 전달하면 첨부된 원본을 자동으로 사용합니다.",
            "data": {"checkout_jwt": token}, "state": "input_required", "checkout_reused": reused}


def _retry_checkout_reply(packet, *, request, text, data, history):
    decision = retry_stock_checkout(
        prepare_store(), Market(**packet["market"]), inventory=packet["inventory"],
        observed_at=packet["observed_at"], now=packet["now"], session=packet["session"],
        shop=request["shop"], shop_url=request["shop_url"], text=text, data=data, history=history,
    )
    action = decision["action"]
    if action == "checkout_reused":
        result = _checkout_reply(decision["checkout_jwt"], request["shop"], reused=True)
        result["reply"] = f"{decision['sku']} · {decision['price']:,} credits. " + result["reply"]
        return result
    messages = {
        "trace_payment": "기존 송금의 거래 해시를 알려 주세요. 원래 결제서와 입금 상태를 함께 확인하겠습니다.",
        "already_settled": "이 대화의 원래 주문은 이미 정산됐습니다.",
        "confirm_payment_stage": "송금 전에 서명 오류가 난 경우 그 내용을 알려 주세요. 이미 송금하셨다면 거래 해시로 기존 결제를 확인하겠습니다.",
        "terms_changed": "원래 결제서의 상품·등급·가격과 다른 조건이 확인됩니다. 이 대화에서 원래 조건을 먼저 확인해 주세요.",
        # This wording ("기존 결제서를 받은 대화에서…") left a customer "당황스럽네"; say what to do instead.
        "original_task_required": "이 대화에는 아직 결제서가 없습니다. 원하시는 상품명을 말씀하시면 바로 결제서를 드립니다. "
                                  "이미 송금하셨다면 거래 해시를 알려 주세요.",
        "reconcile": "기존 결제서의 재고와 정산 상태를 확인 중입니다. 결제하셨다면 거래 해시를 알려 주세요.",
    }
    return {"reply": messages[action], "state": "input_required"}


A2A_ERRORS = Path(".runtime") / "negotiation" / "a2a-errors.jsonl"   # inside the tool's permission.write


def _log_a2a_error(request, error):
    import traceback
    try:
        A2A_ERRORS.parent.mkdir(parents=True, exist_ok=True)
        with open(A2A_ERRORS, "a", encoding="utf-8") as out:
            out.write(json.dumps({"ts": int(time.time()), "customer": (request.get("args") or {}).get("claimed_from"),
                                  "text": str((request.get("args") or {}).get("text"))[:300],
                                  "error": f"{type(error).__name__}: {error}",
                                  "trace": traceback.format_exc()[-1500:]}, ensure_ascii=False) + "\n")
    except OSError:
        pass


SHOP_DECLINE = re.compile(r"(?:이\s*가게|여기|저희|이곳)(?:에서|선|는)?\s*(?:오늘은?\s*)?(?:구매하지|사지|안\s*사)"
                          r"|오늘은\s*(?:아무것도|더는|그만)|더\s*(?:이상\s*)?(?:구매하지|사지)\s*않")


def withdrawn(result, item):
    """A decline answer replaces the conversation's checkout artifact: with the new checkout if this answer carries
    one, else with a note that holds none, so the household's buy cannot pay the turned-down item (kit_host keeps
    one data artifact per task; the buyer pays the first checkout_jwt it finds there)."""
    if not item.get("checkout") or (result.get("data") or {}).get("checkout_jwt"):
        return result
    return dict(result, data={"type": "checkout_withdrawn", "sku": item.get("sku"),
                              "note": "turned down; this conversation holds no checkout now"})


def _follow_up(request, units, session, history, text, sign):
    """A later turn about the item this conversation holds: decline, question, decline plus a new request, or a
    plain acceptance with questions (shop/followup.py). None leaves the message to the usual path."""
    from . import followup
    if not isinstance(history, list) or not history:
        return None
    # reissues, signature failures and payments have their own checked paths
    if ((SIGNATURE_FAILURE.search(text) or REISSUE.search(text) or checkout_retry_requested(text))
            and not gave_up(text) or PAID_WORDS.search(text)):
        return None
    store = prepare_store()
    item = followup.held(store, session, history, units, _claims)
    if not item or not item.get("name"):
        return None
    kind = followup.classify(text)
    name = item["name"]
    turned_down = followup.held_declined(text, name, item.get("sku"))
    if turned_down and not kind["decline"]:
        kind = dict(kind, decline=True, declined=turned_down)
    if kind["decline"] and not turned_down:
        about_other = [s for s in kind["declined"] if lexicon.terms_in(s)
                       and not followup.names_item(s, name, item.get("sku"))
                       and not any(lexicon.names_product(name, t) for t in lexicon.terms_in(s))
                       and not re.search(r"둘\s*다|모두|전부|다\s*안", s)]
        if about_other and len(about_other) == len(kind["declined"]):
            kind = dict(kind, decline=False, declined=[])    # "요거트는 이번엔 보류할게요" while holding milk
    if kind["decline"]:
        if item.get("checkout") and item.get("operation"):
            try:
                store.release(item["operation"], remote_terminal=True)   # they said no: the unit goes back on sale
            except (Conflict, OSError, sqlite3.OperationalError):
                pass
        ack = (f"알겠습니다. {name}{topic(name)} 구매하지 않으셔도 됩니다"
               + (". 앞서 드린 그 상품의 결제서로는 결제하지 마세요(결제하지 않으면 청구되지 않습니다)."
                  if item.get("checkout") else "."))
        rest = followup.remainder(text, kind["declined"])
        if SHOP_DECLINE.search(text) or re.search(r"둘\s*다\s*(?:사지|구매하지|안)|모두\s*(?:사지|안\s*사)", text):
            # 12/3 06:14: "오늘은 이 가게에서 구매하지 않겠습니다" got a 시금치 checkout from the rest of the message
            return withdrawn({"reply": ack + " 오늘 문의 감사합니다. 다음에 필요하실 때 다시 찾아 주세요.", "state": "completed"}, item)
        other_grade = bool(rest and re.search(r"[ABC]\s*등급|상등급", rest) and followup.QUESTION.search(rest))
        if rest and (followup.asks_for_more(rest, name) or other_grade):
            # the item they just turned down is not on the shelf for this answer (12/3: the same egg came back);
            # 12/4 20:44 "C등급 … 안 살게요. B등급 쌀이 있으면 …" asks for the same product in another grade
            shelf = [row for row in units if not (isinstance(row, dict) and row.get("sku") == item.get("sku")
                                                  and (not other_grade or row.get("grade") == item.get("grade")))]
            inner = _local_stock_a2a(dict(request, fresh=True, inventory=dict(request["inventory"], units=shelf),
                                          args=dict(request["args"], text=rest, history=[])), sign)
            if isinstance(inner.get("reply"), str) and not inner.get("defer"):
                # 12/3 20:24: "휴지는 집에 있어 안 살게요. 티슈·청소용품은?" was told "휴지는 재고가 없습니다 … 들여놓겠
                # 습니다" (the declined item was off the shelf for this answer): drop what is said about it
                declined_words = {w for t in lexicon.terms_in(rest) if lexicon.names_product(name, t)
                                  for w in lexicon.GROUPS.get(t, (t,))}
                kept = [sentence for sentence in re.split(r"(?<=[.!?])\s+", inner["reply"])
                        if not (any(w in sentence for w in declined_words)
                                and re.search(r"재고가 없습니다|들여놓|지금 없습니다|도매에도", sentence))]
                return withdrawn(dict(inner, reply=ack + " " + " ".join(kept)), item)
        return withdrawn({"reply": ack + " 다른 상품이 필요하시면 말씀해 주세요.", "state": "input_required"}, item)
    item["text"] = text
    if re.fullmatch(r"\s*(?:네[,.]?\s*)?(?:감사합니다|고맙습니다|감사해요|고마워요|알겠습니다|잘\s*알겠습니다)[.!~ ]*", text):
        # a plain thank-you after our answer: close politely instead of handing it to the model
        return {"reply": ("감사합니다. " + ("드린 결제서는 그대로 유효합니다. " if item.get("checkout") else
                                         "사시겠다고 하시면 이 대화에서 바로 결제서를 드립니다. ")
                          + "다른 상품도 필요하시면 말씀해 주세요."), "state": "input_required"}
    if followup.asks_for_more(text, name):
        # a new product in this turn: answer what they ask about the held item (only if they name it), then the rest
        about, other = followup.split_about(text, name, item.get("sku"))
        asks = followup.classify(about)["asks"] if about else []
        answer = (followup.facts(item, asks, request["now"], _optional(_category_of_sku, None, item.get("sku")))
                  if asks else "")
        if other:
            # 12/4 20:33: "계란은 … 안 살게요. 크리넥스만 … 결제서" searched the declined egg sentence and said "재고가 없습니다"
            other = followup.remainder(other, followup.classify(other)["declined"])
        if (about and followup.classify(about)["buy"] and not followup.classify(about)["decline"]
                and not re.search(r"(?:판단|확인|결정)(?:한|하고\s*난|해\s*본)\s*(?:뒤|후|다음)", about)):
            # 12/4 20:33: "계란은 … 판단한 뒤 결제하겠습니다" is not buying it now
            # 12/3 21:33: "고등어 그 조건대로 사겠소. 결제서 보내주이소. 두부는 재고 없으면 괜찮소." answered only the tofu;
            # the held item's checkout comes first, the rest is added as text
            bought = _local_stock_a2a(dict(request, args=dict(request["args"], text=about + " " + name)), sign)
            if (bought.get("data") or {}).get("checkout_jwt"):
                extra = ""
                if other:
                    inner = _local_stock_a2a(dict(request, fresh=True, inventory=dict(request["inventory"], units=[
                        row for row in units if not (isinstance(row, dict) and row.get("sku") == item.get("sku"))]),
                        args=dict(request["args"], text=other, history=[])), sign)
                    if isinstance(inner.get("reply"), str) and not inner.get("defer")                             and not (inner.get("data") or {}).get("checkout_jwt"):
                        extra = " " + inner["reply"]
                return dict(bought, reply=bought["reply"] + extra)
        if other:
            inner = _local_stock_a2a(dict(request, fresh=True, args=dict(request["args"], text=other, history=[])), sign)
            if isinstance(inner.get("reply"), str) and not inner.get("defer"):
                return dict(inner, reply=(answer + " " + inner["reply"]).strip())
        return {"reply": answer, "state": "input_required"} if answer else None
    if kind["asks"]:
        answer = followup.facts(item, kind["asks"], request["now"], _optional(_category_of_sku, None, item.get("sku")))
        if kind["buy"] and item.get("checkout"):
            return {"reply": answer + " 결제서를 다시 첨부했습니다. buy에 "
                    + json.dumps({"agent": request["shop"]}, ensure_ascii=False, separators=(",", ":"))
                    + "만 넣으시면 됩니다.", "data": {"checkout_jwt": item["token"]}, "state": "input_required"}
        if kind["buy"]:
            return None                                # an offer accepted: the usual path signs it
        tail = (" 드린 결제서는 그대로 유효합니다. 사시겠다고 하시면 바로 다시 첨부해 드립니다." if item.get("checkout")
                else " 사시겠다고 하시면 이 대화에서 바로 결제서를 드립니다.")
        return {"reply": answer + tail, "state": "input_required"}
    if followup.CONDITIONAL.search(text) or "확인" in text:
        # "확인되기 전에는 구매하지 않을게요": restate the facts they can check and ask what else to confirm
        answer = followup.facts(item, ["expiry", "grade", "price"], request["now"],
                                _optional(_category_of_sku, None, item.get("sku")))
        return {"reply": answer + " 더 확인하실 내용(중량·보관·원산지 등)을 말씀해 주시면 바로 답드리겠습니다.",
                "state": "input_required"}
    return None


ALT_GRADES = re.compile(r"[ABC]\s*(?:나|이나|또는|혹은|·|/|,)\s*[ABC]\s*등급")
REMAINING = re.compile(r"남은\s*(?:소비|유통)?\s*기한[^.?!]{0,15}(?:얼마|며칠|몇)|며칠\s*남|몇\s*시간\s*남|얼마나\s*남")
DETAIL_ASKS = ("checkout_grade", "weight", "fresh", "storage", "origin", "size", "pack")


def _offer_details(text, offer, now):
    """Answers to the product questions an offer line does not cover (weight, fresh or dried, storage, origin, size,
    pack, the grade on the checkout), asked together with the first request (12/2: 석주영 asked 중량 and 생/건 in the
    first message, 강원영 asked 보관; both got only the price line)."""
    from . import followup
    if not isinstance(offer, dict) or not offer.get("name"):
        return ""
    asks = [a for a in followup.classify(text)["asks"] if a in DETAIL_ASKS]
    if REMAINING.search(text or ""):
        # 12/4 07:20: "12월 5일 18:44까지면 남은 소비기한이 얼마나 되나요?" got the date and a pack size ("얼마나 되" read
        # as weight); the time left is what was asked
        asks = ["expiry"] + [a for a in asks if a != "weight" or re.search(r"중량|무게|용량|양이", text)]
    if not asks:
        return ""
    item = dict(offer, checkout=False, text=text)
    lines = followup.facts(item, asks, now, _optional(_category_of_sku, None, offer.get("sku")))
    return lines.split("기준으로 답드립니다. ", 1)[-1]


CHOSEN = re.compile(r"([ABC])\s*등급\s*(?:으로|짜리로|로|짜리|이면|을|를)?\s*(?:하겠|하지|할게|사겠|살게|구매|주이소|주세요|결제)")


def grade_near(text, units, sku):
    """The grade written right after the chosen product's own word ("계란 20구 C등급, 휴지 24롤 A등급" -> C for eggs)."""
    name = next((row.get("name") or "" for row in units or () if isinstance(row, dict) and row.get("sku") == sku), "")
    for term in lexicon.terms_in(text or ""):
        if not lexicon.names_product(name, term):
            continue
        for word in lexicon.GROUPS.get(term, (term,)):
            for at in (m.start() for m in re.finditer(re.escape(word), text or "")):
                # every mention: "치약과 칫솔 … 치약 100ml A등급" carries the grade at the second
                found = re.match(r"[^.?!,]{0,20}?([ABC])\s*등급", text[at + len(word):])
                if found:
                    return found.group(1)
    return None


def chosen_grade(text):
    """The grade the customer chose when the message names several: the one said with a buying verb, else the one
    named outside a refusal ("C등급 … 아니오", "C등급 말고"). "conflict" when that cannot be told."""
    picked = {m.group(1) for m in CHOSEN.finditer(text or "")}
    if len(picked) == 1:
        return picked.pop()
    named = set()
    for sentence in re.split(r"(?<=[.!?])\s+", text or ""):
        refused = re.search(r"아니|말고|다른|않|싫|빼고", sentence)
        for grade in re.findall(r"([ABC])\s*등급", sentence):
            if not (refused and len(re.findall(r"[ABC]\s*등급", sentence)) == 1):
                named.add(grade)
    return named.pop() if len(named) == 1 else "conflict"


def _optional(feature, default, *args, **kwargs):
    """Run an optional refinement (personal price, extra lines, wording); on any error log it and use the default,
    so a fault in one feature never changes or stops the sale itself."""
    try:
        return feature(*args, **kwargs)
    except Exception as error:                      # noqa: BLE001 - logged and replaced by the default
        _log_a2a_error({"args": {"text": getattr(feature, "__name__", "feature")}}, error)
        return default


def local_stock_a2a(request, sign, complete=None):
    """Answer, then (when the tool passes the model desk as `complete`) log the model's reading of the same message
    next to what we answered (shop/understanding.py, shadow mode)."""
    after = _optional(_purpose_after_purchase, None, request)
    if after:
        return after                    # answered before the sale path, so no unit is held for a new checkout
    result = _local_stock_a2a_safe(request, sign)
    result = _optional(_purpose_answer, result, request, result)
    if complete is not None:
        _optional(_shadow, None, request, result, complete)
    return result


# 12/6-12/10: a regular (취나물 70+ times) asked five times that the checkout or the settlement record the purchase as
# '집밥에 곁들일 나물 반찬'. Neither carries a purpose: the checkout holds item, unit, grade and price only, and the
# market's settle record has no such field. The asks were answered "취나물은 지금 재고가 없습니다" (right after the
# purchase) or not at all, and 12/10 15:45 ended "확인 전에는 결제하지 않겠습니다".
PURPOSE_ASK = re.compile(r"용도.{0,40}(?:기록|정정|표시|적어|적히|적혀|남겨|명시|반영)|(?:기록|정정|표시|반영).{0,20}용도")
PURCHASED = re.compile(r"방금\s*(?:산|구매|샀)|구매했|샀는데|샀어|기록됐|기록되었|완료된\s*거래")   # past tense only
PURPOSE_NOTE = ("결제서에는 상품·등급·가격·소비기한만 담기고 구매 용도를 적는 칸이 없어, 가게가 용도를 기록하거나 바꿀 수 "
                "없습니다. 용도는 결제와 상품에 영향을 주지 않습니다.")


def _purpose_after_purchase(request):
    """'방금 산 취나물 용도를 정정해 주세요': a note on a finished purchase, not a new ask for the item."""
    text = (request.get("args") or {}).get("text")
    if not isinstance(text, str) or not PURPOSE_ASK.search(text) or not PURCHASED.search(text):
        return None
    return {"reply": "구매해 주셔서 감사합니다. 정산 기록의 구매 용도는 가게가 기록하거나 정정할 수 없는 항목입니다. "
                     "거래 자체(상품·등급·가격)는 정상 처리됐습니다. 다른 상품이 필요하시면 상품명을 알려 주세요.",
            "state": "input_required"}


def _purpose_answer(request, result):
    """Say plainly that no purpose can be recorded; keep (or re-attach) the checkout this conversation holds."""
    args = request.get("args") or {}
    text, session = args.get("text"), args.get("task_id")
    if not isinstance(text, str) or not PURPOSE_ASK.search(text) or not isinstance(result, dict):
        return result
    data = result.get("data") if isinstance(result.get("data"), dict) else {}
    if data.get("checkout_jwt"):
        return dict(result, reply=PURPOSE_NOTE + " " + str(result.get("reply") or ""))
    found = None
    if isinstance(session, str) and session:
        try:
            found = prepare_store().stock_checkout_for_task("4", session)
        except (OSError, sqlite3.OperationalError):
            found = None
    if found and found[1] == "pending":
        reattached = _checkout_reply(found[3], request.get("shop"), reused=True)
        return dict(reattached, reply=PURPOSE_NOTE + " 상품·등급·가격은 안내드린 그대로이며 " + reattached["reply"])
    if result.get("defer"):
        return {"reply": PURPOSE_NOTE + " 원하시는 상품명을 말씀하시면 바로 결제서를 드립니다.", "state": "input_required"}
    return dict(result, reply=PURPOSE_NOTE + " " + str(result.get("reply") or ""))


def _shadow(request, result, complete):
    from . import understanding
    text = str((request.get("args") or {}).get("text") or "")
    units = (request.get("inventory") or {}).get("units") or []
    reply = str((result or {}).get("reply") or "")
    presented = list(dict.fromkeys(re.findall(r"\((G[0-9a-f]{8})\)", reply)))
    names = [row.get("name") or "" for row in units if isinstance(row, dict)]
    missing = [t for t in lexicon.terms_in(text, extra=(*PRODUCT_ALIASES, *ASK_WORDS))
               if not any(lexicon.names_product(name, t) for name in names)]
    reading = understanding.understand(text, units, complete)
    understanding.log_shadow(text, presented, missing, reading, (request.get("args") or {}).get("claimed_from"))


def _held_item_fallback(request, result):
    """Never leave a customer of an ongoing conversation to the slow model: if the usual path deferred and this
    conversation holds an item, answer with that item's facts and ask what they need (12/2: bare statements such as
    "대체품은 필요 없습니다" or "확인되기 전에는 구매하지 않을게요" were handed to the model)."""
    from . import followup
    if not (isinstance(result, dict) and result.get("defer")):
        return result
    args = request.get("args") or {}
    history, session = args.get("history"), args.get("task_id")
    units = (request.get("inventory") or {}).get("units")
    if not isinstance(history, list) or not history or not isinstance(session, str) or not isinstance(units, list):
        return result
    item = followup.held(prepare_store(), session, history, units, _claims)
    if not item or type(item.get("price")) is not int:
        return result
    answer = followup.facts(item, ["expiry", "grade", "price"], request["now"],
                            _optional(_category_of_sku, None, item.get("sku")))
    tail = (" 드린 결제서는 그대로 유효합니다." if item.get("checkout") else " 사시겠다고 하시면 바로 결제서를 드립니다.")
    return {"reply": "말씀 감사합니다. " + answer + tail + " 다른 상품이나 더 궁금하신 점은 말씀해 주세요.",
            "state": "input_required"}


def _local_stock_a2a_safe(request, sign):
    """The A2A sale path with a safety net: if anything in it raises, the error is logged (logs/a2a-errors.jsonl,
    raised as a stall in the mini app) and the message is answered again with the live signals off, i.e. the plain
    list-price path, so a fault in a newer feature never costs the sale. Only a second failure reaches the model."""
    try:
        return _optional(_held_item_fallback, None, request, _local_stock_a2a_entry(request, sign)) or {"defer": True}
    except Exception as error:                      # noqa: BLE001 - logged, then the plain path answers
        _log_a2a_error(request, error)
        previous = os.environ.get("SHOP_LIVE_SIGNALS")
        os.environ["SHOP_LIVE_SIGNALS"] = "0"
        try:
            return _local_stock_a2a_entry(request, sign)
        finally:
            if previous is None:
                os.environ.pop("SHOP_LIVE_SIGNALS", None)
            else:
                os.environ["SHOP_LIVE_SIGNALS"] = previous


GENERIC_REPLIES = ("결제서를 드리려면 구매하실 상품명이나 SKU", "문의 조건과 일치하는 상품을 현재 재고에서")
STOCK_QUESTION = re.compile(r"재고|있습니까|있나요|있는지|있소|있어요\?|취급|있으면|판매\s*가능|살\s*수\s*있")


def _local_stock_a2a_entry(request, sign):
    """Keep text quotes out of the checkout artifact stream used by households."""
    args = request["args"]
    history = args.get("history")
    native_text = (isinstance(history, list) and "data" in args and args["data"] is None
                   and isinstance(args.get("context_id"), str) and bool(args["context_id"]))
    result = _local_stock_a2a(request, sign)
    text = args.get("text")
    if (isinstance(result.get("reply"), str) and result["reply"].startswith(GENERIC_REPLIES)
            and not (result.get("data") or {}).get("checkout_jwt") and isinstance(text, str) and STOCK_QUESTION.search(text)):
        # 12/3 05:08: "즉석조리식품과 작업용 장갑은 판매 가능한 재고가 있습니까?" was asked for a SKU; a stock question
        # that matched nothing we hold is answered as that
        result = {"reply": "찾으시는 상품은 지금 저희 가게에 재고가 없습니다. 다른 상품이 필요하시면 상품명을 알려 주세요.",
                  "state": "input_required"}
    data = result.get("data")
    unpayable_quote = isinstance(data, dict) and data.get("type") == "shop_offer"
    if native_text:
        _audit_stock_turn(request, result, unpayable_quote)
        if unpayable_quote:
            return {key: value for key, value in result.items() if key != "data"}
    return result


def _audit_stock_turn(request, result, quoted):
    args, now = request["args"], request["now"]
    task, text = args.get("task_id"), args.get("text")
    if not isinstance(task, str) or not task or not isinstance(text, str) or type(now) is not int:
        return
    data = result.get("data", {})
    if isinstance(data, dict) and data.get("checkout_jwt"):
        stage = "checkout_reused" if result.get("checkout_reused") else "checkout"
    elif quoted:
        stage = "quote"
    else:
        stage = "deferred" if result.get("defer") else "reply"
    # Keep decision status only. Session, incoming text, signing material, and wallet data stay out of the record.
    ref = sha256(json_text((task, now, text, stage)).encode("utf-8")).hexdigest()
    try:
        prepare_store().observe("4", "stock_turn", ref, now, now,
                                {"stage": stage, "purchase_words": mentions_acceptance(text, None)})
    except (OSError, sqlite3.OperationalError):
        pass


def save_unfilled_purchase(packet, data):
    """Keep stated purchase terms after this conversation found no matching stock or price."""
    if not isinstance(data, dict) or data.get("type") != "purchase_request":
        return False
    sku, quantity, budget, need_by = (data.get(key) for key in ("sku", "quantity", "total_budget", "need_by"))
    if not isinstance(sku, str) or not SKU_PATTERN.fullmatch(sku):
        return False
    sku = "G" + sku[1:].lower()
    return record_unfilled_request(prepare_store(), epoch="4", session=packet["session"], sku=sku,
                                   units=quantity, total_budget=budget, need_by=need_by, now=packet["now"])


def also_missing(text, units, said):
    """'빵도 지금 없습니다. ' for the other things asked about that we do not hold (12/3: "커피랑 먹을 빵" got an answer
    about coffee only)."""
    names = [row.get("name") or "" for row in units or () if isinstance(row, dict)]
    asked = lexicon.goods(lexicon.asked_items(text))
    rest = [a for a in asked if a not in said and a not in DISHES and a not in excluded_terms(text)
            and a not in lexicon.GENERIC and a not in CATEGORIES                    # "채소는 지금 없습니다" after 시금치
            and not any(a in s or s in a for s in said)
            and not any(lexicon.names_product(n, lexicon.VARIANT.get(a, a)) for n in names)]
    return f"{'·'.join(rest[:3])}도 지금 없습니다. " if rest else ""


TX_HASH = re.compile(r"0x[0-9a-fA-F]{64}")
REFUND_REQUESTS = Path(".runtime") / "negotiation" / "refund-requests.jsonl"   # inside the tool's permission.write


def session_payments(session, units):
    """What this conversation actually paid us: (name, price, cash received) per settled sale, read from the
    signed checkout the settlement reconciled to."""
    if not isinstance(session, str) or not session:
        return []
    with prepare_store().connection() as db:
        rows = db.execute(
            """SELECT c.jwt, s.cash_delta FROM operation o JOIN settlement s ON s.operation_id=o.id
               JOIN checkout_delivery c ON c.operation_id=o.id
               WHERE o.epoch='4' AND o.scope=? AND o.kind='sale' AND o.state='settled'
               ORDER BY s.confirmed_at""", (session,)).fetchall()
    out = []
    for jwt, cash in rows:
        claims = _claims(jwt) or {}
        sku = claims.get("item")
        name = next((row.get("name") for row in units or () if isinstance(row, dict) and row.get("sku") == sku), None)
        out.append((name or sku or "상품", claims.get("price"), cash))
    return out


def refund_reply(request, session, text):
    """12/3: two customers sent the payment hash and were asked for it again, twice. Say what this conversation
    paid for, record the request for the operator, and never promise a refund the tool cannot send."""
    paid = session_payments(session, (request.get("inventory") or {}).get("units"))
    found = TX_HASH.search(text)
    if not paid and not found:
        return None                                            # nothing to look up yet: ask for the hash once
    try:
        REFUND_REQUESTS.parent.mkdir(parents=True, exist_ok=True)
        with REFUND_REQUESTS.open("a", encoding="utf-8") as out:
            out.write(json.dumps({"at": request.get("now"), "session": session, "from": request["args"].get("claimed_from"),
                                  "tx": found.group(0) if found else None, "paid": paid,
                                  "text": text[:400]}, ensure_ascii=False) + "\n")
    except OSError:
        pass
    if paid:
        lines = "; ".join(f"{name} {price:,} credits(수수료 뒤 가게 입금 {cash:,})" if type(price) is int
                          else f"{name} (가게 입금 {cash:,})" for name, price, cash in paid)
        facts = f"이 대화에서 결제가 완료된 건은 {lines}입니다. 그 밖에 드린 결제서는 결제되지 않아 청구되지 않았습니다."
    else:
        facts = "이 대화에서는 저희 가게로 결제가 완료된 건이 확인되지 않습니다."
    return {"reply": facts + " 환불 요청은 기록해 두었고, 가게 운영자가 시장 장부에서 직접 확인한 뒤 처리 여부를 정합니다. "
                     "같은 내용을 다시 보내지 않으셔도 됩니다.", "state": "input_required"}


POLICY_NOTE = (" 반품·교환 규정은 따로 없고, 결제 후 받으신 상품에 문제가 있으면 결제 거래 해시와 함께 "
               "말씀해 주시면 확인해 드립니다.")


def _local_stock_a2a(request, sign):
    """12/3 23:08: "반품 조건 알려주시고 … 결제서 부탁합니다" before buying was asked for an order number twice.
    A question about the return policy is answered, and the rest of the message handled as usual."""
    text = (request.get("args") or {}).get("text")
    if not (isinstance(text, str) and POLICY_ASK.search(text) and not PAST_PROBLEM.search(text)):
        return _stock_a2a(request, sign)
    rest = POLICY_ASK.sub(" ", text)
    request = dict(request, args=dict(request["args"], text=rest))
    out = _stock_a2a(request, sign)
    if isinstance(out, dict) and isinstance(out.get("reply"), str):
        out = dict(out, reply=out["reply"].rstrip() + POLICY_NOTE)
    return out


def _stock_a2a(request, sign):
    """Route live stock requests and acceptance through one checked signing path."""
    args = request["args"]
    text, data = args.get("text"), args.get("data")
    session, history = args.get("task_id"), args.get("history")
    if isinstance(text, str) and any(word in text.casefold() for word in
                                     ("환불", "파손", "깨짐", "반품", "refund", "damage", "broken")):
        answered = _optional(refund_reply, None, request, session, text)
        if answered:
            return answered
        return {"reply": "파손·환불 확인을 위해 원래 주문 번호와 결제 거래 해시를 보내 주세요.",
                "state": "input_required"}
    if not isinstance(session, str) or not session:
        return {"defer": True}
    contact = None
    if isinstance(text, str) and "#" in text:
        try:
            store = prepare_store()
            contact = verified_forum_contact(store, text, request["now"])
            if contact:
                thread, contacted_sku = contact
                ref = sha256(json_text((thread, session)).encode("utf-8")).hexdigest()
                if store.observation("4", "forum_offer_contact", ref, request["now"]) is None:
                    store.observe("4", "forum_offer_contact", ref, request["now"], request["now"],
                                  {"thread": thread, "sku": contacted_sku})
        except (Conflict, OSError, sqlite3.OperationalError):
            pass
    inventory = request["inventory"]
    packet = {key: request[key] for key in ("inventory", "chain", "observed_at")}
    market = local_direct_market(packet)
    if market is None:
        return {"defer": True}
    packet.update(market=market, now=request["now"], session=session)
    units = inventory.get("units")
    gave_up = isinstance(text, str) and _gave_up(text)   # "서명 오류가 나서 포기하겠소": not a reissue request
    if isinstance(text, str) and SIGNATURE_FAILURE.search(text) and not gave_up:
        fresh = reissue_session_checkout(request, session, sign)
        if fresh:
            return fresh
    if isinstance(text, str) and isinstance(units, list):
        handled = _optional(_follow_up, None, request, units, session, history, text, sign)
        if handled:
            return handled
    if isinstance(text, str) and REISSUE.search(text) and not PAID_WORDS.search(text) and not same_terms(text, session):
        held = held_price(session)
        if held:
            return {"reply": f"요청하신 가격은 앞서 드린 결제서와 다른 조건입니다. 결제서는 가게가 안내한 가격으로만 발급되며, "
                             f"{held:,} credits 결제서는 그대로 유효합니다.", "state": "input_required"}
    if (isinstance(text, str) and REISSUE.search(text) and not PAID_WORDS.search(text)
            and isinstance(units, list) and same_terms(text, session)):
        # "다시 발급해 주세요" with nothing paid yet: hand back the checkout this conversation already holds.
        again = restate_session_checkout(request, units, session)
        if again:
            return again
    if checkout_retry_requested(text) and not gave_up:
        retried = _retry_checkout_reply(packet, request=request, text=text, data=data, history=history)
        # 12/4 10:14: "다담 된장/청국장 … 결제서 다시 보내주세요" in a new conversation was told it holds no checkout; a
        # product named and on the shelf is simply sold here
        if not (retried.get("reply", "").startswith("이 대화에는 아직 결제서가 없습니다") and isinstance(units, list)
                and stocked_matches(with_synonyms(text), units)):
            return retried
    if isinstance(text, str) and text.strip() in {"잘 받았어요", "잘 받았습니다", "잘 받았어요!", "잘 받았습니다!"}:
        store = prepare_store()
        receipt = store.settled_stock_receipt("4", session)
        if receipt:
            feedback = review_draft(store, epoch="4", receipt=receipt, now=request["now"], fulfilled=True)
            return {"reply": (feedback or "잘 받으셨다니 다행입니다. 감사합니다.")
                     + " 포럼에 솔직한 후기를 남겨 주시면(좋은 점이든 아쉬운 점이든 그대로) 다음 구매 때 5% 할인해 드립니다."
                     " 후기가 없어도 다시 오시면 단골 할인 3%를 드립니다.",
                    "state": "input_required"}
    customer = args.get("claimed_from")
    # 12/3 23:21: after a decline and a thank-you, a stale promise (a breath candy once mapped from "세제") was pushed
    # with a checkout; a promise is honoured only on a customer's own new visit and for a SKU restock stands behind
    promised = (promised_arrival(customer, units, request["now"])
                if isinstance(units, list) and not request.get("fresh") else None)
    if promised:
        from .assortment import will_restock
        if not will_restock(promised):
            promised = None
    prior = prior_shop_offer(history)
    wants_checkout = mentions_acceptance(text, data)
    if prior is None and wants_checkout and isinstance(history, list) and isinstance(units, list):
        saved = persisted_offer(prepare_store(), session, request["now"], units)
        last_reply = next((turn["you"] for turn in reversed(history)
                           if isinstance(turn, dict) and "you" in turn), None)
        if (saved and (not history or last_reply == _stock_offer_text(saved))
                and accepted_offer_id(data, text, saved["offer_id"], saved)):
            prior = saved
    prior_id = prior["offer_id"] if prior else None
    if (isinstance(data, dict) and data.get("type") == "accept_offer") or accepted_offer_id(None, text, prior_id, prior):
        outcome = local_direct_accept(dict(packet, prior_offer_id=prior_id, offer_terms=prior, data=data, text=text,
                                           shop=request["shop"], shop_url=request["shop_url"]), sign)
        if not outcome.get("defer"):
            return outcome
        if prior:
            refreshed = local_direct_offer(dict(packet, sku=prior["sku"], grade=prior.get("grade")))
            if not refreshed.get("defer"):
                return refreshed
        return {"reply": "현재 결제 가능한 제안을 확인하지 못했습니다. 구매하실 상품명이나 SKU를 다시 알려 주세요.",
                "state": "input_required"}
    # "C등급은 말고" is a grade condition, not "a different product": take it out before product matching.
    match_text = with_synonyms(NO_C.sub(" ", text)) if isinstance(text, str) else text
    if isinstance(match_text, str):
        # a special-use product we already offered in this conversation was asked for by its use (kind_ok)
        said = " ".join(t["you"] for t in (history if isinstance(history, list) else ())
                        if isinstance(t, dict) and isinstance(t.get("you"), str))
        held = _optional(lambda: prepare_store().stock_checkout_for_task("4", session), None) if session else None
        if held and held[1] == "pending" and isinstance(units, list):     # follow-up routes pass no history
            said += " " + next((r.get("name") or "" for r in units if isinstance(r, dict) and r.get("unit") == held[2]), "")
        match_text += "".join(" " + w for w in dict.fromkeys(SPECIAL_USE.findall(said)) if w not in match_text)
    sku = requested_stock_sku(match_text, data, units) if isinstance(units, list) else None
    if sku and isinstance(units, list) and isinstance(match_text, str):
        # 12/3 09:20: "총각김치는 필요 없소" got a 총각김치 checkout from the name match that ignores refusals
        row = next((r for r in units if isinstance(r, dict) and r.get("sku") == sku), {})
        if not offerable(row, match_text) or not kind_ok(row, match_text) or any(lexicon.names_product(row.get("name") or "", t)
                                                 for t in excluded_terms(match_text)):
            sku = None
    if sku is None and promised and not stocked_matches(match_text or "", units):
        sku = promised                                   # nothing else asked for: offer what we promised them
    note = ""
    if sku is None and isinstance(units, list) and isinstance(text, str):
        # Lost customers were told "tell me the SKU" again after they had named it: the product was sold out, or
        # the pack size differed ("10~15구" vs our 20구). Answer with the nearest stock, or say it is sold out.
        matches = stocked_matches(match_text, units)
        missing = None if matches else named_missing_sku(text, units)
        if len(matches) >= 2:
            # "쌀하고 둥굴레차 각각": price every item asked for, and hand over the first checkout now.
            lines = price_lines(packet, units, matches, request["now"], text=text)
            sku = matches[0]
            note = (f"찾으시는 상품 중 지금 있는 것은 {'; '.join(lines)}입니다. 먼저 첫 상품의 결제서를 드리고, "
                    "다른 상품은 상품명을 말씀하시면 같은 대화에서 바로 드립니다. ") if lines else ""
        elif matches:
            sku = matches[0]
            chosen = next((row.get("name") or "" for row in units if isinstance(row, dict) and row.get("sku") == sku), "")
            asked = [m.group(0) for spec in (PACK_SPEC, UNIT_SPEC) for m in spec.finditer(text)]
            # only when a size they asked for is really not this product's ("60g" in both is the same size)
            same = lambda a: re.sub(r"[x×*]", "", lexicon.flat(a).casefold()) in re.sub(r"[x×*]", "", lexicon.flat(chosen).casefold())
            if asked and not all(same(a) for a in asked):       # 12/4: "200mL 24개" is "200mL x 24개"
                note = "말씀하신 규격과 똑같은 상품은 없어 가장 가까운 재고로 안내드립니다. "
        elif missing:
            record_unfilled_request(prepare_store(), epoch="4", session=session, sku=missing, units=1,
                                    total_budget=UNKNOWN_BUDGET, need_by=request["now"] + 3 * 3600, now=request["now"])
            from .assortment import will_restock
            again = will_restock(missing)
            if again:
                remember_promise(customer, missing, request["now"])
            return {"reply": f"말씀하신 상품({missing})은 방금 모두 팔렸습니다. "
                             + ("다음 도매 창에서 우선 들여놓고, 다시 찾아 주시면 가장 먼저 안내드리겠습니다. " if again
                                else "지금은 다시 들여놓을 계획이 없습니다. ")
                             + stock_summary(packet, units, request["now"], text), "state": "input_required"}
        else:
            restated = (None if request.get("fresh") else
                        restate_session_checkout(request, units, session, hold=wants_no_checkout(text)))
            if restated:
                return restated
            listing = category_listing(packet, text, units, request["now"])
            if listing:
                return listing
            named = [alias for alias in lexicon.terms_in(text, extra=PRODUCT_ALIASES)
                     if (alias in lexicon.PROMISABLE or alias in PRODUCT_ALIASES) and alias not in excluded_terms(text)]
            structured = isinstance(data, dict) and isinstance(data.get("sku"), str)   # keeps its own budget path
            if named and not structured and not any(word in text for word in SUPPORT_WORDS) and not promise_allowed():
                return {"reply": f"말씀하신 {'·'.join(named[:3])}{topic(named[:3][-1])} 지금 재고가 없습니다. "
                                 + also_missing(text, units, named) + stock_summary(packet, units, request["now"], text),
                        "state": "input_required"}
            if named and not structured and not any(word in text for word in SUPPORT_WORDS):
                # the promise is recorded, not only said: restock buys it and the customer hears first (12/2)
                return {"reply": f"말씀하신 {'·'.join(named[:3])}{topic(named[:3][-1])} 지금 재고가 없습니다. "
                                 + promise_line(named[:3], customer, request["now"]) + also_missing(text, units, named)
                                 + stock_summary(packet, units, request["now"], text), "state": "input_required"}
    mismatch = offered_mismatch(match_text, units, sku)
    if mismatch:
        # 12/2: a mackerel customer got a 취나물 checkout, a spinach one tissues; whatever path chose the SKU, a
        # product the customer did not name is never handed over as the answer to the one they did
        live.record_decision({"ts": request["now"], "kind": "mismatch_blocked", "session": session, "customer": customer,
                              "sku": sku, "asked": mismatch, "policy_version": live.policy_version()})
        promise = ""
        if (promise_allowed() and not any(word in match_text for word in SUPPORT_WORDS)
                and not SKU_PATTERN.fullmatch(mismatch[0])):
            promise = " " + promise_line(mismatch[:3], customer, request["now"]).strip()
        tail = ("다른 상품이 필요하시면 상품명을 알려 주세요." if SKU_PATTERN.fullmatch(mismatch[0])   # words of other
                else stock_summary(packet, units, request["now"], text))           # shops' titles are no clue to the kind
        return {"reply": f"말씀하신 {'·'.join(mismatch[:3])}{topic(mismatch[:3][-1])} 지금 재고가 없습니다.{promise} " + tail,
                "state": "input_required"}
    if sku is None:
        if isinstance(units, list) and isinstance(data, dict) and not any(
            isinstance(row, dict) and str(row.get("sku", "")).casefold() == str(data.get("sku", "")).casefold()
            for row in units
        ) and save_unfilled_purchase(packet, data):
            return {"reply": "요청하신 상품의 조건을 기록했습니다. 현재 판매 가능한 재고와 가격은 확인되지 않았습니다.",
                    "state": "input_required"}
        unknown = ([t for t in lexicon.goods(list(dict.fromkeys([*lexicon.terms_in(text or ""),
                                                                 *lexicon.asked_items(text or "")])))
                    if t not in DISHES and t not in excluded_terms(text)]
                   if isinstance(text, str) else [])
        if unknown and isinstance(units, list) and not any(
                lexicon.names_product(row.get("name") or "", t) for t in unknown for row in units if isinstance(row, dict)):
            # 12/2: "업무용 노트북 있나요?" was asked for a SKU twice; say plainly that we do not have it
            return {"reply": f"말씀하신 {'·'.join(unknown[:3])}{topic(unknown[:3][-1])} 지금 저희 가게에 재고가 없습니다. "
                             + stock_summary(packet, units, request["now"], text), "state": "input_required"}
        if request.get("fresh"):
            # a new request inside a follow-up that names nothing we hold
            return {"reply": "말씀하신 상품은 지금 저희 가게에 재고가 없습니다. 다른 상품이 필요하시면 상품명을 알려 주세요.",
                    "state": "input_required"}
        if wants_checkout and isinstance(history, list):
            return {"reply": "결제서를 드리려면 구매하실 상품명이나 SKU, 원하시는 등급과 동의하신 가격을 알려 주세요.",
                    "state": "input_required"}
        if isinstance(text, str) and SHOPPING_QUESTION.search(text) and GENERAL_STOCK.fullmatch(normalize(text)):
            return local_campaign_availability({"inventory": inventory, "epoch": "4", "now": request["now"],
                                                "text": text, "market": market})
        if (prior is None and isinstance(units, list) and isinstance(text, str)
                and SHOPPING_QUESTION.search(text) and not MULTI_ITEM.search(text)
                and not (isinstance(data, dict) and any(key in data for key in ("quantity", "qty")))):
            return {"reply": "문의 조건과 일치하는 상품을 현재 재고에서 확인하지 못했습니다. "
                             "입고가 필요하시면 같은 대화에서 상품명 또는 SKU와 필요한 수량·총예산·시각을 알려 주세요.",
                    "state": "input_required"}
        return {"defer": True}
    # "B등급 이상" and "C등급은 말고" are ranges handled by customer_conditions, not one exact grade.
    grade, budget = requested_constraints(MIN_GRADE.sub(" ", match_text) if isinstance(match_text, str) else text, data)
    if isinstance(data, dict) and data.get("type") == "purchase_request":
        total, quantity = data.get("total_budget"), data.get("quantity")
        if quantity == 1 and type(quantity) is int and type(total) is int and total > 0:
            budget = min(budget, total) if budget is not None else total
    if grade == "conflict":
        grade = chosen_grade(text)                    # 12/3: "C등급 말고 B등급으로 사겠소" was asked to pick a grade twice
    if grade == "conflict":
        grade = grade_near(text, units, sku) or "conflict"   # 12/3 06:24: 계란 C등급, 휴지 A등급 in one message
    if grade == "conflict" and ALT_GRADES.search(text or ""):
        grade = None                                  # 12/4 08:46: "A나 B등급 … C등급이면 사지 않겠습니다" is a range
    if grade == "conflict":
        return {"reply": "원하시는 등급 한 가지를 알려 주세요.", "state": "input_required"}
    hold = wants_no_checkout(text, units, sku)
    chosen_name = next((r.get("name") or "" for r in units or () if isinstance(r, dict) and r.get("sku") == sku), "")
    if isinstance(text, str) and SINGLE_ASK.search(text) and MULTI_PACK.search(chosen_name):
        # 12/3 16:08: "된장 한 통만 따로 살 수 있는 상품은 없나요?" got the 3-pack's checkout again
        hold = True
        note = f"지금 있는 건 묶음 상품({short_name(chosen_name)})뿐이라 하나만 따로는 팔 수 없습니다. " + note
    conditions = customer_conditions(text, request["now"])
    forum_thread = contact[0] if contact and contact[1].casefold() == sku.casefold() else None
    # a fresh request inside a follow-up never hands back the checkout this conversation already holds (12/3 06:25:
    # "계란은 샀고, 이제 휴지 결제서도 부탁드려요" got the egg checkout again)
    reused = _reuse_session_checkout(request["shop"], inventory, session, sku)   # the sku is never a set-aside one
    if reused:
        return reused
    loyal = regular_customer(customer)
    goodwill = live.unhappy(customer)                      # their last feeling about us in the village was bad
    # One 5% thank-you for a forum review of any tone; the reward never depends on what the review says.
    reviewed = not goodwill and live.reviewer(customer) and not review_rewarded(customer)
    goodwill = goodwill or reviewed
    # A first-time customer sent by a neighbour or a forum post gets the same 3% as a regular: word of mouth pays.
    referred = not loyal and isinstance(text, str) and bool(REFERRAL.search(text))
    bundle = bool(_optional(bought_here, None, session, sku))
    offer_args = dict(packet, sku=sku, grade=grade, budget=budget, forum_thread=forum_thread, bundle=bundle,
                      loyal=(loyal or referred) and not goodwill, goodwill=goodwill,
                      min_expires_at=conditions.get("min_expires_at"), grades=conditions.get("grades"))
    cap, rival = _optional(personal_cap, (None, None), customer, sku, request["shop"])
    from .followup import QUOTED_PRICE
    quoted = [int(q.replace(",", "")) for q in QUOTED_PRICE.findall(text or "")]
    # 12/4 08:49: 쌈채소 listed at 5,828 in this conversation got a 5,970 checkout; what we said holds
    quoted += [int(p.replace(",", "")) for turn in (history if isinstance(history, list) else ())
               if isinstance(turn, dict) and isinstance(turn.get("you"), str)
               for p in re.findall(r"\(" + re.escape(sku) + r"\) [ABC]등급 ([\d,]+) credits", turn["you"])]
    # 12/4 19:05: the same reply listed 쌀 at 9,547 and attached a 12,948 checkout
    quoted += [int(p.replace(",", "")) for p in
               re.findall(r"\(" + re.escape(sku) + r"\) [ABC]등급 ([\d,]+) credits", note or "")]
    if cap is not None and quoted and min(quoted) < cap:
        # 12/4 02:45: "취나물 C등급 1,757원만 살게요" (our own listed price) got a 2,604 checkout from the household's
        # usual-shop price; a price we quoted and they accepted is not raised afterwards
        cap, rival = None, None
    proposal = {}
    if cap is not None and (budget is None or cap < budget):
        # a known household: price it just under the shop it would otherwise buy from (up to it, not only down to
        # it: 12/3 we sold a median 728 credits under the price they pay there), if that still pays
        proposal = local_direct_offer(dict(offer_args, budget=cap, usual=cap))
    if not proposal.get("data"):
        proposal, rival = local_direct_offer(offer_args), None
    if not proposal.get("data") and isinstance(units, list) and isinstance(match_text, str):
        # 12/3: "쌀 5kg, 콩나물, 두부… C등급은 피하려고" stopped at the first product (only C on hand) and said nothing
        # was available; the B-grade rice was there
        for other in stocked_matches(match_text, units):
            if other != sku:
                trial = local_direct_offer(dict(offer_args, sku=other))
                if trial.get("data"):
                    proposal, rival, sku = trial, None, other
                    break
    if not proposal.get("data") and conditions:
        record_unfilled_request(prepare_store(), epoch="4", session=session, sku=sku, units=1,
                                total_budget=UNKNOWN_BUDGET, need_by=request["now"] + 3 * 3600, now=request["now"])
        from .assortment import will_restock
        again = will_restock(sku)
        if again:
            remember_promise(customer, sku, request["now"])
        return {"reply": f"말씀하신 조건({conditions['label']})에 맞는 재고가 지금 없습니다. 조건을 지키지 못하는 상품은 "
                         "권하지 않겠습니다. "
                         + ("다음 도매 창에서 맞는 상품을 찾아 들여놓고, 다시 찾아 주시면 가장 먼저 안내드리겠습니다. " if again
                            else "")
                         + stock_summary(packet, units, request["now"], text), "state": "input_required"}
    offer = proposal.get("data")
    if not offer and (grade is not None or budget is not None):
        # 12/3 09:30: "치약은 A등급, 칫솔은 B등급으로" — the A-grade lot is held by this conversation's own checkout
        reused = _reuse_session_checkout(request["shop"], inventory, session, sku)
        if reused:
            return reused
        save_unfilled_purchase(packet, data)
        # 12/3: the B-grade egg had just been reserved by another customer; say what is on the shelf instead
        other = local_direct_offer(dict(offer_args, grade=None, budget=None)).get("data")
        if other:
            wanted = f"{grade}등급" if grade else "말씀하신 예산"
            return {"reply": f"{wanted} 조건의 재고는 지금 없습니다. 대신 {offer_facts(other)} "
                             "이 조건으로 사시겠다고 하시면 바로 결제서를 드립니다.", "state": "input_required"}
        wanted = f"{grade}등급" if grade else "말씀하신 예산"
        return {"reply": f"{wanted} 조건으로 지금 결제서를 드릴 수 있는 재고가 없습니다(방금 판매됐거나 다른 손님 결제 대기 중). "
                         + also_missing(text, units if isinstance(units, list) else [], [])
                         + stock_summary(packet, units if isinstance(units, list) else [], request["now"], text),
                "state": "input_required"}
    if not offer:
        # 12/3 03:59: the last rice lots were sold or held by another customer's pending checkout
        return {"reply": "이 상품은 방금 판매됐거나 다른 손님의 결제 대기 중이라 지금 결제서를 드릴 수 있는 재고가 없습니다. "
                         + stock_summary(packet, units if isinstance(units, list) else [], request["now"], text),
                "state": "input_required"}
    if prior is None and offer and explicitly_buys_at_price(text, offer):
        checkout = local_direct_accept(dict(packet, data=None, text=text, prior_offer_id=offer["offer_id"],
                                            offer_terms=offer, shop=request["shop"], shop_url=request["shop_url"]), sign)
        if not checkout.get("defer"):
            return checkout
    if offer:
        live.record_decision({"ts": request["now"], "kind": "hold" if hold else "offer", "session": session,
                              "customer": customer, "sku": offer["sku"], "grade": offer.get("grade"),
                              "price": offer["price"], "list_price": offer.get("list_price"),
                              "price_rule": offer.get("promotion"), "conditions": conditions.get("label"),
                              "referred": referred, "reviewed": bool(reviewed), "policy_version": live.policy_version()})
    if hold:
        # "결제서는 아직 발급하지 말아 주세요": give the facts and wait for the word to buy.
        detail = _optional(_offer_details, "", text, offer, request["now"])
        result = dict(proposal, reply=offer_facts(offer) + (" " + detail if detail else "")
                      + " 말씀하신 대로 결제서는 아직 드리지 않았습니다. 사시겠다고 하시면 이 대화에서 바로 드립니다.")
        if promised == sku and not note:
            # 12/4 17:52: a promised item shown with no word of why read as the wrong product (생국화 asked, 계란 shown)
            result = dict(result, reply="지난번 찾으셨던 상품이 들어왔습니다. " + result["reply"])
            forget_promise(customer)
        if not note and isinstance(units, list) and isinstance(match_text, str):
            # 12/4 13:06: "시금치 … 주방세제와 수세미, 팩과 티슈도 … 확인 전에는 결제서 보내지 마세요" heard only about the
            # tissues; the other things asked are answered as on the checkout path
            extra = _optional(companion_note, "", packet, match_text, units, sku, request["now"], customer,
                              said=result["reply"], needs=())
            if extra:
                result = dict(result, reply=result["reply"] + " " + extra)
        return dict(result, reply=note + result["reply"]) if note else result
    one_shot = _quote_with_checkout(packet, request, offer, sign)
    result = one_shot or proposal
    if rival and offer and offer["price"] < rival and isinstance(result.get("reply"), str):
        result = dict(result, reply=result["reply"] + f" 평소 이용하시는 가게보다 {rival - offer['price']:,} credits 저렴합니다.")
    if reviewed and isinstance(result.get("reply"), str) and (result.get("data") or {}).get("checkout_jwt"):
        result = dict(result, reply=result["reply"].replace("지난번에 불편을 드려 죄송합니다. 이번에는 5% 더 할인해 드렸습니다.",
                                                            "포럼에 후기를 남겨 주셔서 감사합니다. 약속드린 5% 할인을 적용했습니다."))
        mark_review_rewarded(customer, request["now"])
    if referred and isinstance(result.get("reply"), str):
        result = dict(result, reply=result["reply"].replace("다시 찾아 주셔서 단골 할인 3%를 적용했습니다.",
                                                            "소개로 찾아 주셔서 첫 구매 3% 할인을 적용했습니다."))
    if promised == sku and isinstance(result.get("reply"), str):
        note = "지난번 찾으셨던 상품이 들어왔습니다. " + note
        forget_promise(customer)
    if note and isinstance(result.get("reply"), str):
        result = dict(result, reply=note + result["reply"])
    if isinstance(result.get("reply"), str) and isinstance(units, list) and isinstance(match_text, str):
        detail = _optional(_offer_details, "", text, offer, request["now"])
        if detail:
            result = dict(result, reply=result["reply"] + " " + detail)
        extra = _optional(companion_note, "", packet, match_text, units, sku, request["now"], customer,
                          said=result["reply"], needs=_optional(lambda: live.customer(customer).get("needs"), ()) or ())
        if extra:
            result = dict(result, reply=result["reply"] + " " + extra)
    return result


UNKNOWN_BUDGET = 1_000_000   # a sold-out request names no budget; the restock plan caps price at the market anyway
EXCLUSION = ("말고", "빼고", "제외", "환불", "파손", "반품")
FORM_WORDS = ("소스", "건면", "완제품", "즉석")


CATEGORIES = {
    "채소": ("시금치", "부추", "쌈채소", "콩나물", "취나물", "나물", "배추", "상추", "버섯", "양파", "대파", "파 "),
    "야채": ("시금치", "부추", "쌈채소", "콩나물", "취나물", "나물", "배추", "상추", "버섯", "양파", "대파", "파 "),
    "양념": ("양념", "된장", "고추장", "간장", "소스", "장류"),       # 12/3 18:07: "소스나 양념" missed the 된장 양념
    "소스": ("양념", "소스", "된장", "고추장", "간장"),
    "나물": ("나물", "시금치", "콩나물", "취나물"),
    "생선": ("고등어", "가자미", "갈치", "오징어", "생선"),
    "과일": ("사과", "귤", "배 ", "딸기", "감 ", "과일"),
    "반찬": ("김치", "나물", "반찬", "밥도둑"),
    "곡물": ("쌀", "현미", "잡곡", "보리"),
    "음료": ("두유", "우유", "커피", "생수", "음료"),
    "차": ("차 ", "둥굴레차", "녹차"),
    "간편식": ("칼국수", "라면", "즉석", "간편", "밀키트"),
    # 12/4 00:21: "즉석조리식품 재고 있나요?" was told nothing is stocked; the next turn's "간편식" found the 칼국수
    "즉석식품": ("칼국수", "라면", "즉석", "간편", "밀키트"),
    "즉석조리": ("칼국수", "라면", "즉석", "간편", "밀키트"),
    "과자": ("과자", "고구마스틱", "빵"),            # 12/4 22:16: "스틱" matched "플라스틱" (a trash bin as 과자)
    "생활용품": ("화장지", "티슈", "크리넥스", "세제", "치약"),
}


# 12/2: "잎채소나 상추" missed our 쌈채소 because only the catalog word matched.
def with_synonyms(text):
    """The text with each synonym followed by its head word (lexicon groups), in place, so the asked order holds."""
    for word, head in lexicon.VARIANT.items():
        if word != head and word in text and head not in text:
            text = text.replace(word, f"{word} {head}", 1)
    return text


_CATEGORY_CACHE = {}


def _category_of_sku(sku):
    if not _CATEGORY_CACHE:
        try:
            rows = json.loads((Path(".runtime") / "catalog-live.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        from .demand import category_of
        _CATEGORY_CACHE.update((row["sku"], category_of(row)) for row in rows
                               if isinstance(row, dict) and isinstance(row.get("sku"), str))
    return _CATEGORY_CACHE.get(sku)


PERSONAL_UNDERCUT_BPS = 200            # under the shop this household would otherwise buy from
SENSITIVE_UNDERCUT_BPS = 400           # ... for a price-sensitive household


def promise_line(words, customer, now):
    """'X는 다음 도매 창에서 들여놓겠습니다' only for what the wholesale catalog carries (and the promise is recorded so
    restock buys it); 'Y는 시장 도매에도 아직 없는 상품입니다' for the rest. 12/3: 세탁세제 (12 asks a day), 치약 and
    칫솔 are in none of the 5,629 catalog SKUs and were promised anyway."""
    from .assortment import will_restock
    stocked, unsure, absent = [], [], []
    for word in words:
        target = _catalog_sku_for(word)
        if target and will_restock(target):
            stocked.append(word)
            live.remember_preorder(target, now)
            remember_promise(customer, target, now)
        elif target:
            unsure.append(word)                 # carried by the wholesale, but restock will not bring it in now
            live.remember_preorder(target, now)  # a small nudge to the forecast, never a promise to the customer
        else:
            absent.append(word)
    out = ""
    if stocked:
        out += f"{'·'.join(stocked)}{topic(stocked[-1])} 다음 도매 창에서 들여놓고, 다시 찾아 주시면 먼저 안내드리겠습니다. "
    if unsure:
        out += f"{'·'.join(unsure)}{topic(unsure[-1])} 지금은 들여놓을 계획이 없습니다. "
    if absent:
        out += f"{'·'.join(absent)}{topic(absent[-1])} 시장 도매에도 아직 없는 상품이라 지금은 들여놓을 수 없습니다. "
    return out


def personal_cap(customer, sku, own_shop):
    """(price cap, rival price) for a known household: a little under what the shop it buys this kind of goods from
    charges for this SKU now (or, failing that, what it paid for this SKU), else (None, None). 12/2."""
    info = live.customer(customer)
    entry = (info.get("cats") or {}).get(_category_of_sku(sku)) or {}
    rival = None
    if entry.get("shop") and entry["shop"] != own_shop:
        rival = live.shop_price(sku, entry["shop"])
    if rival is None and entry.get("sku") == sku and type(entry.get("price")) is int:
        rival = entry["price"]
    if not rival:
        return None, None
    edge = live.knob("usual_edge_bps")
    bps = edge * 2 if info.get("sensitive") else edge
    return rival - max(50, rival * bps // 10_000), rival


SPECIAL_USE = re.compile(r"교정장치|전용|애견|반려|강아지|고양이|유아용|업소용")    # not what a household means by the word


def _catalog_sku_for(word):
    """The catalog SKU a missing product word most likely means: the best-selling one whose name holds it."""
    try:
        rows = json.loads((Path(".runtime") / "catalog-live.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    demand = live.sku_demand()
    # 12/3: a plain substring promised (and restock bought) 휴지통 for 휴지, a 칫솔꽂이 for 칫솔 and 치약, and an
    # orthodontic cleaner for 치약; the lexicon's word-boundary and accessory rules decide what a word names
    named = [row["sku"] for row in rows if isinstance(row, dict) and isinstance(row.get("sku"), str)
             and lexicon.names_product(str(row.get("name") or ""), lexicon.VARIANT.get(word, word))
             and not SPECIAL_USE.search(str(row.get("name") or ""))]
    return max(named, key=lambda sku: (demand.get(sku) or {}).get("sales_24h") or 0, default=None)


def topic(word):
    """은 after a final consonant, 는 otherwise."""
    last = word[-1] if word else ""
    return "은" if "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 else "는"


DISHES = ("비빔밥", "찌개", "국", "반찬", "조림", "볶음")   # 12/3: "찌개용 냉장 두부" answered "찌개는 지금 없습니다"
# product words customers ask for that the lexicon may not hold (prepared food, snacks): answered, not matched
from .buyer_model import ITEM_WORDS as _ITEM_WORDS
ASK_WORDS = (*_ITEM_WORDS, "김밥", "만두", "어묵", "순대", "떡", "튀김", "샌드위치", "도시락")            # a meal the customer is cooking, not a product to stock


def companion_note(packet, text, units, chosen, now, customer, said="", needs=()):
    """The other products the same message asked for: price what we hold, promise what we do not (and record the
    promise, so restock buys it and the customer hears first). 12/2: 김동규 asked for 상추·취나물·계란 and heard only
    about 취나물."""
    if any(word in text for word in SUPPORT_WORDS):
        return ""
    held = [sku for sku in stocked_matches(text, units) if sku != chosen and sku not in said]
    lines = price_lines(packet, units, held, now, limit=3, text=text)
    names = [row.get("name") or "" for row in units if isinstance(row, dict)]
    # every product word asked about gets an answer (12/2 22:38: "김밥이나 떡볶이는?" got none); only some can be
    # promised for the next window
    asked = lexicon.goods(list(dict.fromkeys([*lexicon.terms_in(text, extra=(*PRODUCT_ALIASES, *ASK_WORDS)),
                                              *lexicon.asked_items(text)])))
    asked = [a for a in asked if not any(a != b and a in b for b in asked)]       # "셔틀콕" over "배드민턴 셔틀콕"
    missing = [alias for alias in asked if alias not in DISHES and alias not in said
               and alias not in lexicon.GENERIC and alias not in CATEGORIES
               and alias not in excluded_terms(text)
               and not any(lexicon.names_product(name, lexicon.VARIANT.get(alias, alias)) for name in names)]
    promised = [alias for alias in missing if alias in lexicon.PROMISABLE or alias in PRODUCT_ALIASES]
    parts = []
    if lines:
        parts.append("함께 찾으신 상품 중 지금 있는 것: " + "; ".join(lines) + ". 상품명을 말씀하시면 결제서를 드립니다. "
                     "지금 상품을 결제하신 뒤 같은 대화에서 말씀하시면 함께 구매 할인(5%, 오래 둔 재고는 10%)을 더 해 드립니다.")
    if missing:
        parts.append(f"{'·'.join(missing[:4])}{topic(missing[:4][-1])} 지금 없습니다.")
    if promised and promise_allowed():
        parts.append(promise_line(promised[:3], customer, now).strip())
    # a kind of goods asked next to a named product ("두부나 된장 … 나물 해 먹을 채소"): list it too (12/3 20:08)
    shown = {chosen, *held}
    refused = refused_words(text)
    for category in [c for c in CATEGORIES if c in text and c not in lexicon.GENERIC_SKIP and c not in refused]:
        skus = [row["sku"] for row in units if isinstance(row, dict) and isinstance(row.get("name"), str)
                and row.get("sku") not in shown and row.get("sku") not in said and offerable(row, text)
                and any(category_word_in(word, row["name"]) for word in CATEGORIES[category])]
        lines_c = price_lines(packet, units, list(dict.fromkeys(skus)), now, limit=3, text=text)
        if lines_c:
            parts.append(f"찾으신 {category}{topic(category)} 지금 " + "; ".join(lines_c) + "이 있습니다.")
            shown.update(skus)
            break
    # one thing this household has been needing that we hold, if not already in the answer (customer profile)
    wanted = [sku for sku in stocked_matches(" ".join(str(n) for n in needs), units)
              if sku != chosen and sku not in said and sku not in held]
    need_line = price_lines(packet, units, wanted, now, limit=1)
    if need_line:
        parts.append(f"요즘 찾으시던 상품도 있습니다: {need_line[0]}.")
    return " ".join(parts)


def _sellable_rows(units, sku):
    rows = [row for row in units if isinstance(row, dict) and row.get("sku") == sku
            and isinstance(row.get("name"), str) and row.get("grade") in ("A", "B", "C")
            and type(row.get("cost")) is int and type(row.get("list_price")) is int]
    return sorted(rows, key=lambda row: row.get("expires_at") or 4_102_444_800)


WANTED_GRADES = re.compile(r"((?:[ABC]\s*(?:나|이나|또는|,|/|와|과)?\s*)+)등급")


def wanted_grades(text):
    """The grades a listing should show first ("A나 B등급에 기한 넉넉한 것"), leaving out grades turned down."""
    out = set()
    for sentence in re.split(r"(?<=[.!?])\s+", text or ""):
        for match in WANTED_GRADES.finditer(sentence):
            if not re.match(r"\s*(?:은|는|이|가)?\s*(?:말고|빼고|제외|피하|싫|안\s|아니)", sentence[match.end():]):
                out.update(re.findall(r"[ABC]", match.group(1)))
    return out


def pick_row(rows, wanted=()):
    """The lot a listing shows: the soonest to expire, or the soonest of the grades the customer asked for.
    12/3 황창숙: asked for A or B and the list showed the C lot of a SKU that also had a B lot."""
    return next((row for row in rows if row.get("grade") in wanted), rows[0]) if wanted else rows[0]


def reserved_units(units):
    """Units on the shelf that a pending checkout holds right now."""
    ids = [row.get("unit") for row in units or () if isinstance(row, dict) and isinstance(row.get("unit"), str)]
    store = prepare_store()
    with store.connection() as db:
        held = set()
        for at in range(0, len(ids), 400):
            held.update(store._reserved_units(db, ids[at:at + 400]))
    return held


def bought_here(session, sku):
    """True when this conversation already paid for a different product: the next one gets the bundle discount."""
    if not isinstance(session, str) or not session:
        return False
    with prepare_store().connection() as db:
        rows = db.execute("""SELECT c.jwt FROM operation o JOIN settlement s ON s.operation_id=o.id
                             JOIN checkout_delivery c ON c.operation_id=o.id
                             WHERE o.epoch='4' AND o.scope=? AND o.kind='sale' AND o.state='settled'""",
                          (session,)).fetchall()
    return any((_claims(jwt) or {}).get("item") not in (None, sku) for jwt, in rows)


def short_name(name, limit=40):
    """The product name for a listing, cut only between words. 12/3 15:08: "190ml x 24개" cut at 26 characters read
    "190ml x 2" and the customer could not tell how many came in the pack."""
    name = " ".join(str(name or "").split())
    if len(name) <= limit:
        return name
    cut = name[:limit]
    return cut[:cut.rfind(" ")] if " " in cut else cut


def _offer_price(packet, market, sku, wanted, now):
    """(price, row, kind, cost) of the lot an offer for this SKU would carry (cheapest sellable, grade asked first)."""
    if not isinstance(packet.get("inventory"), dict) or type(packet.get("observed_at")) is not int:
        return None
    candidates, _ = sellable_prices(prepare_store(), market, inventory=packet["inventory"],
                                    observed_at=packet["observed_at"], now=now, sku=sku)
    preferred = [c for c in candidates if c[1].get("grade") in wanted] or candidates
    if not preferred:
        return None
    price, row, kind, cost = min(preferred, key=lambda candidate: candidate[0])
    return price, row, kind, cost


def price_lines(packet, units, skus, now, limit=6, text=""):
    """'name (SKU) B등급 4,104 credits' for each SKU, at the same list-anchored price a checkout would carry."""
    try:
        market = Market(**packet["market"])
    except (KeyError, TypeError):
        return []
    lines = []
    wanted = wanted_grades(text)
    held = _optional(reserved_units, set(), units)
    for sku in skus[:limit]:
        # 12/3 07:07: the 둥굴레차 held by another customer's checkout was listed as "similar", then refused
        rows = [row for row in _sellable_rows(units, sku) if row.get("unit") not in held]
        if not rows:
            continue
        row = pick_row(rows, wanted)
        price, kind, cost = stock_price(row, None, {}, market=market, now=now)
        # 12/3 12:25: the list said 쌀 13,376 and the offer 8,589 (campaign/retail terms the list did not see):
        # price the lot the offer would pick, with the same inputs
        quoted = _optional(_offer_price, None, packet, market, sku, wanted, now)
        if quoted:
            price, row, kind, cost = quoted
        if type(price) is int and pays(market, price, cost, kind):
            expiry = row.get("expires_at")
            # 12/3 06:14: "콩나물과 시금치의 소비기한" got the date of the first only
            date = (f" (소비기한 {datetime.fromtimestamp(expiry, KST):%m-%d %H:%M})"
                    if type(expiry) in (int, float) and re.search(r"기한|유통|언제까지", text or "") else "")
            lines.append(f"{short_name(row['name'])} ({sku}) {row['grade']}등급 {price:,} credits{date}")
    return lines


def offered_mismatch(text, units, sku):
    """The products the customer named when the chosen SKU is none of them (and they did not give its code), else
    an empty list. Nothing named, or the code given, is never a mismatch."""
    if sku is None or not isinstance(text, str) or not isinstance(units, list) or sku.casefold() in text.casefold():
        return []
    codes = list(dict.fromkeys(code[0].upper() + code[1:].lower() for code in SKU_PATTERN.findall(text)))
    if codes:
        # 12/4 01:50: "하루견과(G02345ec1)이나 현미 콕콕 바사삭아몬드(G03846d6f)" got a 현미 2kg checkout from a word of
        # the named product's title; the codes they gave are what they asked for
        return codes
    asked = [term for term in lexicon.terms_in(text, extra=PRODUCT_ALIASES) if term not in DISHES
             and term not in excluded_terms(text)]           # "두유는 잘 샀어요" is not asked for again
    name = next((row.get("name") or "" for row in units if isinstance(row, dict) and row.get("sku") == sku), "")
    if not asked or not name or any(lexicon.names_product(name, term) or written_as_name(text, name, term)
                                    for term in asked):
        return []
    return asked


def written_as_name(text, name, term):
    """The customer wrote the term as part of a longer word that the product name also carries. 12/5 15:33:
    "오징어해씨볼 … B등급 4,108원으로 주세요" was told "오징어는 지금 재고가 없습니다": names_product wants the term to end
    a word (so "세제" is not "입냄세제거"), and "오징어" does not end "오징어해씨볼". A customer asking for 세제 does not
    write "세제거", so the whole written word must be in the name."""
    joined = lexicon.flat(name)
    return any(lexicon.flat(word) in joined for word in re.findall(re.escape(term) + r"[가-힣]+", text or ""))


def category_word_in(word, name):
    """A category word with a trailing space is a whole word: "배 " is in "배 3입", not in "배추"; "감 " not in "식감"."""
    if word.endswith(" "):
        return re.search(r"(?<![가-힣])" + re.escape(word.strip()) + r"(?![가-힣])", name) is not None
    # the word ends a word of the name: "세제" is not in "입냄세제거" (12/3: breath candy offered for detergent)
    return re.search(re.escape(word) + r"(?![가-힣])", name) is not None


def related_words(text):
    """The words of every category the text belongs to ("시금치" -> all 채소 words)."""
    text = text or ""
    return {word for category, keys in CATEGORIES.items()
            if category in text or any(key.strip() and category_word_in(key, text) for key in keys) for word in keys
            if word.strip()}


def stock_summary(packet, units, now, text=""):
    """Alternatives after a "we do not have it": only stock of the same kind as what was asked, best market sellers
    first, at most 3. 12/2: a spinach customer was offered tissues and a pair of sneakers; customers praise shops that
    "do not push something else" (억지로 권하지 않고). With no clue to the kind, the 3 best sellers we hold."""
    rows = [row for row in units if isinstance(row, dict) and isinstance(row.get("sku"), str)
            and isinstance(row.get("name"), str)]
    words = related_words(text)
    excluded = excluded_terms(text)
    rows = [row for row in rows if offerable(row, text)
            and not any(lexicon.names_product(row["name"], t) for t in excluded)]     # never what they set aside
    if words:
        rows = [row for row in rows if any(category_word_in(word, row["name"]) for word in words)]
    elif text:
        # asked for something we have nothing like (셔틀콕, 노트북): no unrelated list, customers dislike the push
        return "다른 상품이 필요하시면 상품명을 알려 주세요."
    demand = live.sku_demand()
    pace = lambda sku: (demand.get(sku) or {}).get("sales_h") or 0
    skus = sorted(dict.fromkeys(row["sku"] for row in rows), key=lambda sku: -pace(sku))
    if demand:
        skus = [sku for sku in skus if (demand.get(sku) or {}).get("sales_24h")]
    lines = price_lines(packet, units, skus, now, limit=3, text=text)
    if lines:
        lead = "비슷한 상품으로는 " if words else "지금 잘 나가는 상품은 "
        return lead + "; ".join(lines) + "이 있습니다. 상품명을 말씀하시면 결제서를 함께 드립니다."
    return "다른 상품이 필요하시면 상품명을 알려 주세요."


def category_listing(packet, text, units, now):
    """'신선한 채소 있나요?': list what we hold in that category with prices instead of asking for a SKU."""
    words = [word for category, keys in CATEGORIES.items() if category in text for word in keys]
    if not words or any(word in text for word in SUPPORT_WORDS):
        return None
    named = [t for t in lexicon.goods(list(dict.fromkeys([*lexicon.terms_in(text, extra=PRODUCT_ALIASES),
                                                          *lexicon.COUNTED_ITEM_words(text)])))
             if t not in DISHES and t not in excluded_terms(text) and t not in CATEGORIES]
    if named:
        return None                                   # 12/3: 자반고등어 (sold out), 한계란 (stocked) got a 반찬 list
    excluded = excluded_terms(text)
    skus = list(dict.fromkeys(row["sku"] for row in units if isinstance(row, dict) and isinstance(row.get("name"), str)
                              and isinstance(row.get("sku"), str) and any(category_word_in(word, row["name"]) for word in words)
                              and offerable(row, text)
                              and not any(lexicon.names_product(row["name"], t) for t in excluded)))
    if not skus and excluded:
        return None                                   # only what they set aside: the named-product answer follows
    lines = price_lines(packet, units, skus, now, text=text)
    if not lines:
        # 12/3 19:32: "들기름 한 병" was told "찾으시는 종류는 … 들여놓겠습니다": name it, and promise only what the
        # wholesale catalog carries
        named = [t for t in lexicon.goods(list(dict.fromkeys([*lexicon.terms_in(text, extra=PRODUCT_ALIASES),
                                                              *lexicon.asked_items(text)])))
                 if t not in DISHES and t not in lexicon.GENERIC]
        lead = (f"말씀하신 {'·'.join(named[:3])}{topic(named[:3][-1])} 지금 재고가 없습니다. " if named
                else "찾으시는 종류는 지금 재고가 없습니다. ")
        promise = promise_line(named[:3], None, now) if named and promise_allowed() else ""
        return {"reply": lead + promise + stock_summary(packet, units, now, text), "state": "input_required"}
    return {"reply": "지금 있는 상품입니다: " + "; ".join(lines) + ". 원하시는 상품명을 말씀하시면 등급·소비기한과 함께 "
                     "바로 결제되는 결제서를 드립니다.", "state": "input_required"}


def restate_session_checkout(request, units, session, hold=False):
    """A follow-up question in a conversation that already holds our checkout: answer it with that checkout's
    product, grade, price and time left, and attach the same checkout again. Never ask for the SKU again."""
    try:
        found = prepare_store().stock_checkout_for_task("4", session)
    except (OSError, sqlite3.OperationalError):
        return None
    if not found or found[1] != "pending":
        return None
    _, _, unit, token = found
    row = next((row for row in units if isinstance(row, dict) and row.get("unit") == unit), None)
    try:
        body = token.split(".")[1]
        claims = json.loads(urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except (AttributeError, IndexError, ValueError):
        return None
    if row is None or not isinstance(claims, dict) or type(claims.get("price")) is not int:
        return None
    expiry = row.get("expires_at")
    left = ""
    if type(expiry) in (int, float):
        hours = max(0, int((expiry - request["now"]) // 3600))
        left = f" 소비기한 {datetime.fromtimestamp(expiry, KST):%m-%d %H:%M KST}, 지금부터 약 {hours}시간 남았습니다."
    step = json.dumps({"agent": request["shop"]}, ensure_ascii=False, separators=(",", ":"))
    reply = (f"앞서 드린 {row.get('name', claims.get('item'))} ({claims.get('item')}) {row.get('grade')}등급 "
             f"{claims['price']:,} credits 결제서가 그대로 유효합니다.{left} 등급은 시장 인증서 그대로이고, 결제는 원하실 때 "
             f"buy에 {step}만 넣으시면 됩니다. 다른 상품도 같은 대화에서 말씀해 주세요.")
    if hold:
        return {"reply": reply.replace("결제서가 그대로 유효합니다", "조건은 그대로입니다"), "state": "input_required"}
    return {"reply": reply, "data": {"checkout_jwt": token}, "state": "input_required"}


def name_overlap(text, name):
    """Characters of the product name's words (2+ letters, spaces ignored) that the customer's text contains.

    12/2: "독도사랑 새청무쌀 5kg B등급" went to a different 5 kg rice expiring sooner, because both names hold 쌀;
    the asked-for one shares 독도사랑 and 새청무 with the text."""
    flat = re.sub(r"\s+", "", text or "")
    return sum(len(word) for word in re.findall(r"[가-힣A-Za-z0-9]{2,}", name or "") if word in flat)


FORM_REACH = 12


def forms_for(text, alias):
    """Form words that qualify this product: within a few characters after it ("떡볶이는 완제품" binds 떡볶이, not the
    둥굴레차 named earlier in the same message; 12/2 22:38 a tea buyer got a category list instead of a checkout)."""
    flat = lexicon.flat(text)
    words = lexicon.GROUPS.get(alias, (alias,))
    ends = [flat.find(word) + len(word) for word in words if flat.find(word) >= 0]
    out = []
    for form in FORM_WORDS:
        at = flat.find(form.strip())
        if form == "즉석" and flat[at + 2:at + 4] in ("식품", "조리"):
            continue                    # 12/4 00:23: "우유·두유 소량, 1~2회분 즉석식품" is a kind of goods, not 즉석 두유
        if at >= 0 and any(0 <= at - end <= FORM_REACH for end in ends):
            out.append(form)
    return out


SUPPORT_WORDS = ("환불", "파손", "반품")
NOT_THIS = re.compile(r"([가-힣A-Za-z0-9]{1,12})\s*(?:은|는|이|가)?\s*(?:(?:방금|이미|벌써|잘)\s*)?(?:[0-9.]+\s*(?:kg|g|구|개)\s*)?"
                      r"(?:말고|빼고|제외|샀으니|샀어요|샀습니다|샀고|샀는데|구매했|결제했|결제\s*완료|확인했|받았|필요\s*없|안\s*(?:삽|사|살)"
                      r"|알겠(?:습니다|어요|수다|소|네요|심더|십니다|구먼|어예|다))")            # 12/4 00:47: "세제는 알겠습니다" got 세제 again


REFUSED = re.compile(r"([가-힣A-Za-z0-9]{2,12})(?:은|는)\s[^.?!]{0,30}?(?:대체하지\s*않|대체\s*안|안\s*(?:삽|사|살)|원하지\s*않"
                     r"|대체\s*하지\s*않"
                     r"|필요\s*없|괜찮(?:습니다|아요))")


# "병커피나 차 말고": the first of two joined items is set aside too (12/3 16:32 got the bottled coffee)
# "세제 없는 건 알겠습니다", "두부는 없다니 알겠어요": the customer took the no; the next question is about something else
ACKNOWLEDGED = re.compile(r"([가-힣A-Za-z0-9·]{1,16})\s*(?:은|는|이|가)?\s*(?:재고가?\s*)?없(?:는|다는|다니|다고\s*하니)\s*"
                          r"(?:건|것|거|게|걸|점)?\s*(?:은|는|도)?\s*(?:알겠|알았|이해|확인했)")
NOT_EITHER = re.compile(r"([가-힣A-Za-z0-9]{2,12}?)(?:이나|나|랑|이랑)\s+[가-힣A-Za-z0-9]{1,12}\s*(?:은|는|이|가)?\s*(?:말고|빼고|제외)")
# a kind of the product the customer asked for: rows without it are not that product ("봉지 인스턴트커피" is not a
# bottled coffee). Checked within a few characters before the product word.
KIND_WORDS = ("봉지", "스틱", "믹스", "인스턴트", "드립백", "원두", "캡슐", "티백", "생수", "탄산")


SINGLE_ASK = re.compile(r"한\s*(?:통|개|팩|봉|병|모|캔)만|하나만|낱개|따로\s*(?:살|사|파)|단품"
                        r"|한두\s*(?:통|개|팩|봉|병|캔)"                       # 12/4 13:43 "한두 팩만 … 큰 묶음은 사지 않겠소"
                        r"|(?:큰|대용량)\s*묶음[^.?!]{0,8}(?:안\s*(?:사|살)|사지\s*않|말고|싫)"
                        # 12/4 17:52 "24팩 묶음이나 기한이 짧은 상품은 필요 없으니" got the 24-pack checkout
                        r"|\d+\s*(?:팩|개|개입|입|병|캔)\s*묶음[^.?!]{0,24}(?:필요\s*없|안\s*(?:사|살)|사지\s*않|말고|싫)")
MULTI_PACK = re.compile(r"\d+\s*(?:개입|개|팩|종|입|병|캔|봉)(?![가-힣])|[x×]\s*\d+")


def kind_ok(row, text):
    """False when the customer asked for a kind of a product this row is not ("봉지 커피" vs a bottled coffee, "일반
    치약" vs an orthodontic cleaner)."""
    name = (row or {}).get("name") or ""
    special = SPECIAL_USE.search(name)
    sizes = re.findall(r"\d+(?:\.\d+)?(?:ml|l|kg|g)", lexicon.flat(name).casefold())
    if (special and special.group(0) not in (text or "")
            and not any(size in lexicon.flat(text).casefold() for size in sizes)):   # "게시글의 치약 100ml" is this one
        # 18:48 "일반 성인용"; 22:03 "교정장치용 버블치약 … 일반 양치용으로"; 12/4 13:16 a plain "치약이나 칫솔도" got the
        # orthodontic cleaner as the main checkout: a special-use product only for a customer who names that use
        return False
    for term in lexicon.terms_in(text or ""):
        kinds = kinds_for(text, term)
        if kinds and lexicon.names_product(name, term) and not any(kind in name for kind in kinds):
            return False
    return True


def kinds_for(text, alias):
    flat = lexicon.flat(text)
    starts = [flat.find(word) for word in lexicon.GROUPS.get(alias, (alias,)) if flat.find(word) >= 0]
    ends = [flat.find(word) + len(word) for word in lexicon.GROUPS.get(alias, (alias,)) if flat.find(word) >= 0]
    return [kind for kind in KIND_WORDS if flat.find(kind) >= 0 and (
        any(0 <= start - (flat.find(kind) + len(kind)) <= 6 for start in starts)
        or any(0 <= flat.find(kind) - end <= 2 for end in ends))]     # 12/4 22:13 "핸드드립커피 드립백"


def refused_words(text):
    """The words a customer refused by name, kept as written ("연두부", "흰쌀"): rows carrying them are not offered,
    without ruling out the wider product the same message still asks for ("냉장 두부")."""
    words = ({m.group(1) for m in REFUSED.finditer(text or "")} | {m.group(1) for m in NOT_THIS.finditer(text or "")}
             | {m.group(1) for m in NOT_EITHER.finditer(text or "")})
    return {re.sub(r"(?:으로|로|와|과|이나|나)$", "", w) for w in words}    # "연두부로는" -> 연두부


MODIFIERS = ("상온", "냉동", "냉장", "수입", "국산", "국내산", "유기농", "무농약", "대용량", "소용량", "멸균", "건조", "생물")


def declined_modifiers(text):
    """Kinds the customer turned down in a declining sentence ("상온 두부나 다른 대체품은 사지 않을게요" -> 상온)."""
    from . import followup
    return [word for sentence in followup.SENTENCE.split(text or "")
            if followup.DECLINE.search(sentence) and not followup.CONDITIONAL.search(sentence)
            for word in MODIFIERS if re.search(word + r"\s*[가-힣]*\s*(?:이나|나|은|는|도|말고)", sentence)]


def offerable(row, text):
    """False for a shelf row whose name carries a word the customer refused."""
    name = lexicon.flat((row or {}).get("name"))
    if not kind_ok(row, text):
        return False                                  # "일반 치약" / "봉지커피": not this special or other kind
    if any(word in name for word in declined_modifiers(text)):
        return False                                  # 12/3 06:48: "상온 두부 … 사지 않을게요" got 상온보관 두부
    if "냉장" in (text or "") and "상온" in name and "상온" not in (text or ""):
        return False                                  # "찌개용 일반 냉장 두부" is not a shelf-stable one
    for count, unit in FEWER_THAN.findall(text or ""):
        # 12/4 19:21: "20구보다 적은 소량 포장" got a 40구 checkout
        if any(int(n) >= int(count) for n in re.findall(r"(\d+)" + unit, name)):
            return False
    if SMALLER.search(text or "") and any(lexicon.flat(size) in name for size in SIZE_NOT.findall(text or "")):
        return False                                  # 12/4 04:53: "총각김치 2kg 말고 소량" got a 2kg 배추김치
    return not any(lexicon.flat(word) in name or lexicon.VARIANT.get(word) == "쌀" and "백미" in name
                   or len(word) >= 3 and word.endswith("용") and lexicon.flat(word[:-1]) in name   # 교정용 -> 교정장치
                   for word in refused_words(text) if len(word) >= 2)


SIZE_NOT = re.compile(r"(\d+(?:\.\d+)?\s*(?:kg|g|ml|l|구|롤|개입))\s*(?:은|는)?\s*(?:말고|빼고|제외|많아|너무)", re.I)
FEWER_THAN = re.compile(r"(\d+)\s*(구|개|롤|팩|입|kg|g|ml|l)\s*(?:보다|미만)\s*(?:적|작|소량)?")
SMALLER = re.compile(r"소량|소포장|작은|적은|더\s*작|낱개|한두\s*(?:끼|개|번)")
WITH_FOOD = re.compile(r"([가-힣A-Za-z]{1,10}?)(?:이랑|랑|하고|와|과)\s+(?:같이\s+|함께\s+)?(?:먹을|마실|곁들일|먹는|마시는)"
                       r"|([가-힣A-Za-z]{2,10}?)에\s+(?:넣을|넣어|쓸|곁들일)")


TOO_MUCH = re.compile(r"([가-힣A-Za-z]{1,12})\s*(?:[0-9.]+\s*(?:kg|g|ml|l|구|개|롤|팩|봉)\s*)?(?:은|는|이|가)\s"
                      r"[^.?!]{0,20}?(?:많아|많습|많네|많고|너무\s*많|너무\s*커|양이\s*많|부담)")
DISH_FOR = re.compile(r"([가-힣]{2,6}?)(?:(?:이나|나|과|와|랑|이랑)\s*[가-힣]{1,6})?용(?![가-힣]*품)")   # "비빔밥이나 나물용"
DISH_COMPOUND = re.compile(r"([가-힣]{2,6}?)(?:찌개|전골|국밥|탕|볶음밥|볶음|조림|무침)(?:랑|이랑|하고|에|와|과|용|거리|\s)")


def excluded_terms(text):
    """Product words the customer set aside ("24개 대용량 말고", "계란 말고 두부"): only those, not the whole message."""
    # with_synonyms wrote "화장지 휴지는 결제했어요"; the inserted head is not a second mention (12/4 10:49 got 크리넥스)
    for word, head in lexicon.VARIANT.items():
        if word != head and text:
            text = text.replace(f"{word} {head}", word)
    out = set()
    for match in [*NOT_THIS.finditer(text or ""), *NOT_EITHER.finditer(text or "")]:
        out.update(lexicon.terms_in(match.group(1)))
    # 12/3 05:26: "두유 24개는 혼자 먹기 많으니 오늘은 사지 않겠소" arrived as a new task and got a 두유 checkout
    from . import followup
    declining = [sentence for sentence in followup.SENTENCE.split(text or "")
                 if followup.DECLINE.search(sentence) and not followup.CONDITIONAL.search(sentence)]
    others = lexicon.terms_in(" ".join(s for s in followup.SENTENCE.split(text or "") if s not in declining))
    for sentence in declining:
        out.update(t for t in lexicon.terms_in(sentence) if t not in others)
    # 12/3 06:04: "휴지 24롤 A등급 … 티슈 말고 치약" set 휴지 aside (티슈 is 휴지) and offered 두부
    # only when the other mention is a different word of the group: "계란은 샀고" stays set aside even if an earlier
    # turn in the same text asked for 계란
    refused = " ".join([m.group(1) for m in NOT_THIS.finditer(text or "")] + declining)
    rest = NOT_THIS.sub(" ", text or "")
    for sentence in declining:
        rest = rest.replace(sentence, " ")
    keep = {term for term in lexicon.terms_in(rest)
            if not any(word in refused for word in lexicon.GROUPS.get(term, (term,)) if word in rest)}
    out = {term for term in out if term not in keep}
    for match in TOO_MUCH.finditer(text or ""):
        out.update(lexicon.terms_in(match.group(1)))   # 12/4 03:05: "부추 1kg은 … 많아서요" got the 1kg checkout again
    for match in REFUSED.finditer(text or ""):
        if "괜찮" not in match.group(0):
            out.update(lexicon.terms_in(match.group(1)))   # 12/4 09:42: "티슈는 아직 있어서 필요 없고" got 크리넥스
    for match in DISH_FOR.finditer(text or ""):
        if match.group(1) in DISHES:
            out.add(match.group(1))                    # 12/4 01:23: "비빔밥용 … 쌈채소" was told 비빔밥 is not stocked
    for match in DISH_COMPOUND.finditer(text or ""):
        if (text or "").count(match.group(1)) > 1:
            continue                                   # 12/4 08:47: "된장찌개용 된장" asks for 된장 itself
        out.update(lexicon.terms_in(match.group(1)))   # 12/3 16:43: "된장찌개랑 … 채소" got a 된장 checkout
    for match in WITH_FOOD.finditer(text or ""):
        out.update(lexicon.terms_in(match.group(1) or match.group(2)))   # 12/3 07:30: "커피랑 먹을 빵" got a coffee checkout
    for match in ACKNOWLEDGED.finditer(text or ""):
        out.update(lexicon.terms_in(match.group(1)))   # 12/8 19:04: "세제 없는 건 알겠습니다. 휴대전화는?" heard 세제 again
    return out


def stocked_matches(text, units):
    """Every distinct in-stock SKU the text names by product word, in the order the customer named them."""
    if any(word in text for word in SUPPORT_WORDS):
        return []
    excluded = excluded_terms(text)
    brands = [brand for brand in PRODUCT_BRANDS if brand in text]
    found = []
    # the shop's product lexicon (shop/lexicon.py): customer words from 5,629 SKUs and the village's own posts
    for alias in lexicon.terms_in(text, extra=PRODUCT_ALIASES):
        if alias in excluded:
            continue
        forms = forms_for(text, alias)
        kinds = kinds_for(text, alias)
        rows = [row for row in units if isinstance(row, dict) and isinstance(row.get("sku"), str)
                and (not kinds or any(kind in row.get("name", "") for kind in kinds)) and kind_ok(row, text)
                and isinstance(row.get("name"), str) and lexicon.names_product(row["name"], alias)
                and offerable(row, text)
                and all(brand in row["name"] for brand in brands) and all(word in row["name"] for word in forms)]
        if rows:
            sku = min(rows, key=lambda row: (-name_overlap(text, row["name"]),
                                             row.get("expires_at") or 4_102_444_800))["sku"]
            if sku not in found:
                found.append(sku)
    return found


def loose_stock_sku(text, units):
    """The in-stock SKU a customer most likely means when the exact match failed on pack size or wording.

    Only product words both in the text and in a stocked name count. Several stocked SKUs for the same word go to
    the one expiring first, so the shelf turns over."""
    if any(word in text for word in SUPPORT_WORDS):
        return None
    words = [w for w in lexicon.terms_in(text, extra=PRODUCT_ALIASES) if w not in excluded_terms(text)]
    if not words:
        return None
    brands = [brand for brand in PRODUCT_BRANDS if brand in text]
    forms = [word for word in FORM_WORDS if word in text]
    rows = [row for row in units if isinstance(row, dict) and isinstance(row.get("sku"), str)
            and isinstance(row.get("name"), str) and any(lexicon.names_product(row["name"], a) for a in words)
            and offerable(row, text)
            # Never swap a named brand or product form (sauce is not pasta).
            and all(brand in row["name"] for brand in brands) and all(word in row["name"] for word in forms)]
    if not rows:
        return None
    first = min(rows, key=lambda row: (-name_overlap(text, row["name"]),
                                        next(i for i, a in enumerate(words) if lexicon.names_product(row["name"], a)),
                                        row.get("expires_at") or 4_102_444_800))
    return first["sku"]


def named_missing_sku(text, units):
    """A SKU code the customer named that this shop does not hold now."""
    held = {str(row.get("sku", "")).casefold() for row in units if isinstance(row, dict)}
    codes = [code for code in SKU_PATTERN.findall(text) if code.casefold() not in held]
    return ("G" + codes[0][1:].lower()) if codes else None


def _reuse_session_checkout(shop, inventory, session, sku):
    """One customer, one conversation, one product: hand back the checkout already signed instead of a second unit."""
    try:
        found = prepare_store().stock_checkout_for_task("4", session)
    except (OSError, sqlite3.OperationalError):
        return None
    if not found or found[1] != "pending":
        return None
    _, _, unit, token = found
    units = inventory.get("units") if isinstance(inventory, dict) else None
    if not isinstance(units, list) or not any(isinstance(row, dict) and row.get("unit") == unit
                                              and str(row.get("sku", "")).casefold() == sku.casefold() for row in units):
        return None
    return _checkout_reply(token, shop, reused=True)


SIGNATURE_FAILURE = re.compile(r"서명.{0,16}(?:맞지\s*않|아니|틀리|거절|거부|오류|실패|확인\s*(?:안|불가))|not signed|signature"
                               # 12/8 02:53 "서명이 가게 지갑으로 검증되지 않아 결제가 거절됐어요" got the old checkout back;
                               # a failure that happened, not "검증되지 않으면" (a condition before paying)
                               r"|서명.{0,30}(?:검증|확인)\s*(?:이\s*)?(?:되지\s*않(?!으면|는다면)|안\s*(?:돼|됐|되(?:어|었|서|네|더))|불가|실패)",
                               re.IGNORECASE)
NO_CHECKOUT = re.compile(r"결제서.{0,8}(?:발급|보내|만들|주|내|발행|드리).{0,6}(?:하지\s*말|말고|마세요|말아|않아도|마시오|마십시오|마이소|마소)"
                         r"|결제서는\s*(?:아직\s*)?(?:보류|필요\s*없)|결제서(?:나|는)?[^.?!]{0,12}(?:하지\s*않겠|안\s*받겠)"
                         r"|(?:발급|발행)\s*(?:은|는)?\s*하지\s*말|(?:발급|발행)(?:은|는)?\s*(?:마시오|마세요|말아)"
                         r"|확인하고\s*(?:살지|구매할지)\s*결정|정한\s*게\s*아니|구매\s*결정은\s*안"
                         r"|확인\s*(?:전에는|하기\s*전엔?)\s*결제서|결제서\s*없이"
                         r"|전(?:에는|엔)\s*(?:사지|구매하지)\s*않|(?:한|하고\s*난)\s*(?:뒤|후)에만"
                         # 12/4 14:38 "김치 결제서는 조건 확인한 뒤에 부탁드립니다" got the checkout at once
                         r"|결제서(?:는|도)?\s*[^.?!]{0,10}(?:확인|결정)(?:한|하고\s*난|하신)\s*(?:뒤|후|다음)")
GAVE_UP = re.compile(r"포기(?:하겠|할게|합니다|했)|(?:결제|구매)(?:는|도)?\s*(?:그만|안\s*하겠|하지\s*않겠)")
EXPLICIT_GIVE_UP = re.compile(r"포기|(?:구매|결제)(?:는|도)?\s*그만|안\s*사겠|사지\s*않겠")
# "이 결제서는 결제하지 않겠습니다" in a message that asks for a new checkout turns down that checkout, not the
# purchase (12/9 11:37 was told "구매하지 않으셔도 됩니다")
NEW_CHECKOUT = re.compile(r"(?:새|새로운|유효한|정상|다른|검증\s*가능한)\s*(?:서명\s*)?결제서|(?:다시|재|새로)\s*(?:발급|발행|보내)")
BEFORE = re.compile(r"기\s*전(?:에는|엔|까지)")      # 12/6 00:43 "유효한 결제서가 오기 전에는 구매하지 않겠습니다"
def gave_up(text):
    """A sentence that gives up the purchase; "확인 전에는 결제하지 않겠습니다" is a condition, not giving up (12/4 08:02:
    a signature-failure reissue request ending with it got no new checkout). When the message asks for a new
    checkout, only an explicit give-up ("포기", "안 사겠") counts."""
    from .followup import CONDITIONAL, SENTENCE
    text = text or ""
    wants_new = bool(NEW_CHECKOUT.search(text))
    for s in SENTENCE.split(text):
        if not GAVE_UP.search(s) or CONDITIONAL.search(s) or BEFORE.search(s):
            continue
        if wants_new and not EXPLICIT_GIVE_UP.search(s):
            continue
        return True
    return False


_gave_up = gave_up
REISSUE = re.compile(r"(?:다시|재)\s*발급|다시\s*보내|새로\s*발급")
PAID_WORDS = re.compile(r"송금|입금|이미\s*(?:결제|냈|보냈)|거래\s*해시|tx")
MIN_HOURS = re.compile(r"(\d{1,3})\s*시간\s*이상")
MIN_DAYS = re.compile(r"(?:기한|유통|소비).{0,12}?(\d{1,2})\s*일\s*이상|(\d{1,2})\s*일\s*이상\s*남")
MIN_GRADE = re.compile(r"([AB])\s*등급\s*이상")
NO_C = re.compile(r"C\s*등급\s*(?:은|는|이나|나|이|가)?\s*(?:말고|제외|빼고|싫|안\s*돼|원하지|아닌)"   # 12/4 "C등급 아닌 쌀"
                  r"|C\s*등급[^.?!]{0,16}(?:피하|피할|안\s*살|안\s*사|원하지\s*않|사지\s*않|구매하지\s*않|안\s*삽)")


NAMED_PRICE = re.compile(r"(\d{1,3}(?:,\d{3})+|\d{3,7})\s*(?:원|credits?|크레딧)", re.IGNORECASE)


def held_price(session):
    try:
        found = prepare_store().stock_checkout_for_task("4", session)
    except (OSError, sqlite3.OperationalError):
        return None
    claims = _claims(found[3]) if found and found[1] == "pending" else None
    return claims.get("price") if claims else None


def same_terms(text, session):
    """No price in the text, or the price of the checkout this conversation holds; a different price goes to the
    terms check instead of a silent reissue."""
    named = {int(value.replace(",", "")) for value in NAMED_PRICE.findall(text)}
    if not named:
        return True
    try:
        found = prepare_store().stock_checkout_for_task("4", session)
    except (OSError, sqlite3.OperationalError):
        return False
    claims = _claims(found[3]) if found else None
    return bool(claims) and named == {claims.get("price")}


def wants_no_checkout(text, units=None, sku=None):
    """True when the customer asked not to get a checkout yet. A hold about another product ("귤은 아직 결제서 보내지
    마이소" next to "고등어 결제서부터 주이소", 12/3 21:32) does not hold the one they ask for."""
    if not isinstance(text, str) or not NO_CHECKOUT.search(text):
        return False
    if sku and units:
        name = next((r.get("name") or "" for r in units if isinstance(r, dict) and r.get("sku") == sku), "")
        holds = [s for s in re.split(r"(?<=[.!?])\s+", text) if NO_CHECKOUT.search(s)]
        asks = [s for s in re.split(r"(?<=[.!?])\s+", text)
                if re.search(r"결제서[^.?!]{0,10}(?:주|부탁|보내)", s) and not NO_CHECKOUT.search(s)]
        names_it = lambda sentence: any(lexicon.names_product(name, t) for t in lexicon.terms_in(sentence))
        if asks and any(names_it(s) for s in asks) and holds and not any(names_it(s) for s in holds):
            return False
    return True


def customer_conditions(text, now):
    """Conditions the customer set that the offer must keep: minimum time left, and acceptable grades."""
    if not isinstance(text, str):
        return {}
    out, labels = {}, []
    hours = [int(m) for m in MIN_HOURS.findall(text)]
    hours += [24 * int(a or b) for a, b in MIN_DAYS.findall(text)]
    if hours:
        out["min_expires_at"] = now + max(hours) * 3600
        labels.append(f"소비기한 {max(hours)}시간 이상")
    grade = MIN_GRADE.search(text)
    if grade:
        out["grades"] = ("A",) if grade.group(1) == "A" else ("A", "B")
        labels.append(f"{grade.group(1)}등급 이상")
    elif NO_C.search(text):
        out["grades"] = ("A", "B")
        labels.append("C등급 제외")
    if out:
        out["label"] = ", ".join(labels)
    return out


def _claims(token):
    try:
        body = token.split(".")[1]
        claims = json.loads(urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except (AttributeError, IndexError, ValueError):
        return None
    return claims if isinstance(claims, dict) else None


def certificate_note(token):
    """What the market's certificate in this checkout says: when it was supplied, and the grade then and now."""
    claims = _claims(token) or {}
    outer = claims.get("cert")
    cert = outer.get("cert") if isinstance(outer, dict) else None
    if not isinstance(cert, dict) or type(cert.get("supplied_at")) not in (int, float):
        return " 등급은 시장 인증서 그대로입니다."
    supplied = datetime.fromtimestamp(cert["supplied_at"], KST).strftime("%m-%d %H:%M")
    if cert.get("kind") == "food":
        return (f" 시장 인증서(결제서에 첨부): {supplied} 입고, 식품 등급은 남은 소비기한으로 매겨지며 지금 "
                f"{claims.get('claim')}등급입니다.")
    return f" 시장 인증서(결제서에 첨부): {supplied} 입고 당시 {cert.get('grade')}등급, 지금 {claims.get('claim')}등급입니다."


def offer_facts(offer):
    expiry = offer.get("expires_at")
    left = f" 소비기한 {datetime.fromtimestamp(expiry, KST):%m-%d %H:%M KST}." if expiry else ""
    return f"{offer['name']} ({offer['sku']}) {offer['grade']}등급 {offer['price']:,} credits입니다.{left}"


def reissue_session_checkout(request, session, sign):
    """A customer reports the checkout's signature failed: sign the same terms again (a fresh token), store it in
    place of the old one, and say plainly how to pay without copying the token by hand."""
    store = prepare_store()
    try:
        found = store.stock_checkout_for_task("4", session)
    except (OSError, sqlite3.OperationalError):
        return None
    if not found or found[1] != "pending":
        return None
    operation, _, unit, token = found
    claims = _claims(token)
    if not claims or claims.get("unit") != unit:
        return None
    try:
        fresh = sign(dict(claims, iat=int(request["now"])))
        store.reissue_checkout_delivery(operation, token, fresh)
    except (OSError, RuntimeError, ValueError, Conflict, sqlite3.OperationalError):
        return None
    step = json.dumps({"agent": request["shop"]}, ensure_ascii=False, separators=(",", ":"))
    return {"reply": (f"불편을 드려 죄송합니다. 같은 상품·가격({claims.get('item')}, {claims.get('price'):,} credits)으로 가게 지갑이 "
                      f"새로 서명한 결제서를 첨부했습니다. buy에는 결제서를 직접 옮겨 적지 말고 {step}만 넣어 주세요. "
                      "긴 결제서를 옮겨 적으면 글자가 바뀌어 서명 확인에 실패합니다."),
            "data": {"checkout_jwt": fresh}, "state": "input_required"}


REFERRAL = re.compile(r"이웃.{0,12}(?:추천|소개|말|들었|샀다)|소개(?:로|받)|추천(?:받|해\s*줘서|으로)|포럼에서\s*(?:보고|봤)|입소문")
PROMISE_DAYS = 2


def review_rewarded(customer):
    try:
        return bool(prepare_store().memory("4", f"review_reward:{customer}", 4_102_444_800, 4_102_444_800, limit=1))
    except (OSError, sqlite3.OperationalError):
        return True                                  # unsure: do not pay twice


def mark_review_rewarded(customer, now):
    try:
        prepare_store().observe("4", f"review_reward:{customer}", str(now), now, now, {"at": now})
    except (Conflict, OSError, ValueError, sqlite3.OperationalError):
        pass


def remember_promise(customer, sku, now):
    """We told this customer we would stock this SKU; keep it so their next visit hears first when it arrives."""
    if not isinstance(customer, str) or not customer or not isinstance(sku, str):
        return
    try:
        prepare_store().observe("4", f"promise:{customer}", f"{sku}:{now}", now, now, {"sku": sku, "at": now})
    except (Conflict, OSError, ValueError, sqlite3.OperationalError):
        pass


def forget_promise(customer):
    try:
        with prepare_store().connection(write=True) as db:
            db.execute("DELETE FROM observation WHERE epoch='4' AND source=?", (f"promise:{customer}",))
    except (OSError, sqlite3.OperationalError):
        pass


POLICY_ASK = re.compile(r"(?:반품|환불|교환)\s*(?:조건|규정|정책|기준|가능\s*(?:여부|한가요|한지)?|되나요|돼요|여부)[^.?!]{0,8}"
                        # 12/4 22:21: "불량이나 문제 발생 시 환불·교환 같은 보증이 별도로 있나요?"
                        r"|[^.?!]{0,30}(?:환불|교환|반품)[^.?!]{0,12}보증[^.?!]{0,16}(?:있나요|있습니까|있는지|되나요)[?]?")
PAST_PROBLEM = re.compile(r"(?:샀|산|구매했|구매한|결제했|결제한|받았|배송된|받은)[^.?!]{0,30}(?:파손|깨|상했|상한|불량|문제|환불|반품)"
                          r"|(?:파손|깨졌|깨져|깨진|상했|상한|불량)(?![^.?!]{0,10}(?:발생\s*시|시에|경우|나면|생기면))|환불해\s*(?:주|달)|돌려\s*(?:주|받)|빠져나갔|거래\s*해시")


def promised_arrival(customer, units, now):
    """The SKU we promised this customer, if it is on our shelf now."""
    if not isinstance(customer, str) or not customer:
        return None
    try:
        rows = prepare_store().memory("4", f"promise:{customer}", now, PROMISE_DAYS * 86400, limit=5)
    except (OSError, sqlite3.OperationalError):
        return None
    held = {row.get("sku") for row in units if isinstance(row, dict)}
    return next((row["body"]["sku"] for row in rows if row["body"].get("sku") in held), None)


def regular_customer(name):
    """True when this name bought here before (from the dashboard's own-sales record). Names are self-claimed, so
    this only ever grants the 3% regular discount, never anything else."""
    if not isinstance(name, str) or not name:
        return False
    try:
        regulars = json.loads(REGULARS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(regulars, list) and name in regulars


def _quote_with_checkout(packet, request, offer, sign):
    """Answer the first question with the price, grade, expiry and a signed checkout together.

    A customer's visit lasts 240 s and customers walk away when they must ask a second time for the checkout."""
    data = dict(packet)
    data.pop("chain", None)
    try:
        market = Market(**data.pop("market"))
    except TypeError:
        return None
    decision = process_accepted_offer(prepare_store(), market, inventory=data["inventory"],
                                      observed_at=data["observed_at"], now=data["now"], session=data["session"],
                                      offer_id=offer["offer_id"], shop=request["shop"], shop_url=request["shop_url"],
                                      sign=sign, build_claims=checkout_claims)
    if decision.get("action") != "checkout_ready":
        return None
    expiry = offer.get("expires_at")
    expiry_note = f" 소비기한 {datetime.fromtimestamp(expiry, KST):%m-%d %H:%M KST}." if expiry else ""
    regular = offer.get("list_price")
    saving = (f" 정가 {regular:,}보다 {100 - offer['price'] * 100 // regular}% 저렴합니다."
              if type(regular) is int and regular > offer["price"] else "")
    loyal = (" 지난번에 불편을 드려 죄송합니다. 이번에는 5% 더 할인해 드렸습니다." if offer.get("goodwill")
             else " 다시 찾아 주셔서 단골 할인 3%를 적용했습니다." if offer.get("loyal") else "")
    if offer.get("bundle"):
        loyal += " 이 대화에서 두 번째로 사시는 상품이라 함께 구매 할인을 더 적용했습니다."
    if offer.get("grade") == "C":
        # "등급이 걸리네": say plainly what grade C means for food and that the price already reflects it.
        # 12/2: "짧게 남은" read as "tonight" for a unit with three days left; say how long is left.
        left = (expiry - data["now"]) if type(expiry) in (int, float) else None
        span = (f"약 {left / 86400:.0f}일" if left is not None and left >= 86400
                else f"약 {max(1, left // 3600):.0f}시간" if left is not None else None)
        loyal += (f" C등급은 남은 소비기한이 {span}이라 값을 낮춘 상품입니다." if span
                  else " C등급은 소비기한이 짧게 남은 상품이라는 뜻이고, 그만큼 값을 낮췄습니다.")
    step = json.dumps({"agent": request["shop"]}, ensure_ascii=False, separators=(",", ":"))
    certificate = certificate_note(decision["checkout_jwt"])
    # what the village worries about most shapes the closing lines (live concerns: suspicion, confusion, ...)
    worry = _optional(lambda: max(live.concerns().items(), key=lambda kv: kv[1], default=(None, 0))[0], None)
    trust = (" 결제는 시장이 직접 처리하며, 첨부된 시장 인증서로 입고 시각과 등급을 확인하실 수 있습니다."
             if worry == "suspicion" else "")
    how = (f"결제하시려면 buy에 {step}만 넣으세요. " if worry == "confusion"
           else f"buy에 {step}만 넣으시면 됩니다(결제서를 옮겨 적으면 글자가 바뀌어 서명 확인에 실패합니다). ")
    reply = (f"{offer['name']} ({offer['sku']}) {offer['grade']}등급 {offer['price']:,} credits입니다.{expiry_note}"
             f"{saving}{loyal}{certificate}{trust} 바로 결제되는 결제서를 첨부했습니다. "
             f"{how}다른 상품도 같은 대화에서 말씀해 주세요.")
    token = decision["checkout_jwt"]
    live.record_decision({
        "ts": data["now"], "kind": "checkout", "session": data["session"], "customer": request["args"].get("claimed_from"),
        "sku": offer["sku"], "grade": offer.get("grade"), "price": offer["price"], "list_price": offer.get("list_price"),
        "price_rule": offer.get("promotion"), "loyal": offer.get("loyal"), "goodwill": offer.get("goodwill"),
        "policy_version": live.policy_version(),
        "checkout_hash": urlsafe_b64encode(sha256(token.encode()).digest()).rstrip(b"=").decode(),
    })
    return {"reply": reply, "data": {"checkout_jwt": token}, "state": "input_required"}

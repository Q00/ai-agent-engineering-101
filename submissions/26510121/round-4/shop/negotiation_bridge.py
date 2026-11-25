"""JSON boundary for shop-owned negotiation state inside a forged adapter."""

from base64 import urlsafe_b64decode
from dataclasses import asdict, fields, replace
import json
from pathlib import Path

from .aftercare import ReturnEvidence, claim_warranty_refund, record_goodwill_checkout, refund_campaign_ready, return_plan
from .campaign import campaign_post, campaign_terms, clearance_price, record_campaign_price
from .negotiation import Stock, Turn, negotiate
from .opportunity import REQUEST_TTL, Shelf, record_unfilled_request, shortlist, unfilled_requests
from .policy import Item, Lot, Market, Supply
from .presence import PublicItem, current_items, demand_hints
from .social import linked_market_facts
from .store import Conflict, Store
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
    return [asdict(row) for row in shortlist(market=market, own_shop=packet["own_shop"], now=now,
                                            first_supply_ready_at=packet["first_supply_ready_at"], shelves=shelves,
                                            inquiries=inquiries, public_sales=(), peer_stock=(), demand_age=REQUEST_TTL)]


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
    items = [PublicItem(**row) for row in info.pop("items")[:20]]
    if not market.current(now):
        return None
    if kind in {"clearance", "flash", "special"}:
        active = campaign_terms(prepare_store(), market.epoch, [item.sku for item in items], now)
        if not active:
            return None
        info["live_prices"] = {sku: entry["price"] for sku, entry in active.items()}
        info["valid_until"] = min(info["valid_until"], *(entry["valid_until"] for entry in active.values()))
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

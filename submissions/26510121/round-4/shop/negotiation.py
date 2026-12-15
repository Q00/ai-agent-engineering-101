"""Stateful, local negotiation decisions for an officially forged A2A adapter.

This module takes normalized and freshness-checked inputs. The caller owns API
access, identity proof, stock refresh, signing and settlement verification.
"""

from dataclasses import asdict, dataclass
import hashlib
import sqlite3

from .controller import Inquiry, STANDARD_MAX_DISCOUNT_PCT, advise
from .intent import detect_form
from .policy import normalize
from .store import Conflict, busy_error, json_text


MAX_CONCESSIONS = 2
OFFER_TTL = 45


@dataclass(frozen=True)
class Turn:
    session: str
    event: str
    kind: str
    product: str = ""
    qty: int | None = None
    budget: int | None = None
    need_by: int | None = None
    form: str | None = None
    bid: int | None = None
    offer_id: str | None = None
    verified_buyer: str | None = None
    only_skus: tuple[str, ...] | None = None
    excluded_skus: tuple[str, ...] | None = None

    def fingerprint(self):
        fields = asdict(self)
        for field in ("only_skus", "excluded_skus"):
            if fields[field] is None:
                del fields[field]
        return hashlib.sha256(json_text(fields).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Stock:
    catalog: tuple
    lots: tuple
    prices: dict
    hold_values: dict
    evidence_ids: tuple[str, ...]
    policy_version: str
    observed_at: int
    valid_until: int


def negotiate(store, turn, market, now, stock):
    """Record one decision per event and return local instructions to the adapter."""
    _validate(turn)
    signature = turn.fingerprint()
    if (not market.current(now) or not 0 <= stock.observed_at <= now < stock.valid_until
            or not stock.evidence_ids):
        return {"action": "refresh", "reason": "stale_stock_or_rules"}
    try:
        return _persist_turn(store, turn, market, now, stock, signature)
    except sqlite3.OperationalError as error:
        if busy_error(error):
            return {"action": "refresh", "reason": "store_busy"}
        raise


def _persist_turn(store, turn, market, now, stock, signature):
    for _ in range(2):
        revision, state, replay = store.negotiation_state(market.epoch, turn.session, turn.event, signature)
        if replay is not None:
            if replay.get("offer") and (
                now >= replay["offer"]["expires_at"] or state.get("offer") != replay["offer"]
                or state.get("phase") in {"declined", "completed"}
                or (replay["action"] == "reserve_then_checkout"
                    and (state.get("active_operation") != replay.get("operation_id")
                         or store.operation_status(replay["operation_id"]) not in {"reserved", "pending"}))
            ):
                return {"action": "refresh", "reason": "offer_no_longer_active"}
            return replay
        original = state.copy()
        result = _decide(store, turn, market, now, stock, state)
        if result["action"] in {"refresh", "pending"} and state == original:
            return result
        try:
            store.save_negotiation(market.epoch, turn.session, turn.event, signature, revision, state, result)
        except Conflict:
            continue
        return result
    return {"action": "refresh", "reason": "concurrent_turn"}


def _validate(turn):
    if (
        not turn.session or not turn.event or max(len(turn.session), len(turn.event), len(turn.product)) > 240
        or turn.kind not in {"request", "counter", "accept", "decline"}
        or turn.form not in {None, "ready", "ingredient"}
        or any(value is not None and (type(value) is not int or value < 1)
               for value in (turn.qty, turn.budget, turn.bid, turn.need_by))
        or (turn.qty is not None and turn.qty > 20)
        or (turn.kind == "counter" and turn.bid is None)
        or any(value is not None and (
            not isinstance(value, (list, tuple)) or len(value) > 20
            or any(not isinstance(sku, str) or not 1 <= len(sku) <= 64 for sku in value)
        ) for value in (turn.only_skus, turn.excluded_skus))
    ):
        raise ValueError("invalid normalized negotiation turn")


def _decide(store, turn, market, now, stock, state):
    offer = state.get("offer")
    if state.get("phase") == "accepted":
        operation = state["active_operation"]
        status = store.operation_status(operation)
        if status == "reserved" and now >= offer["expires_at"]:
            store.expire_unsigned(now)
            status = store.operation_status(operation)
        if status != "released":
            return {"action": "pending", "reason": "accepted_checkout_in_progress"}
        _reduce_completed(state, turn, offer)
        state.update(phase="request", offer=None, settled_receipts=[])
        state.pop("active_operation", None)
        offer = None
    if turn.kind != "request":
        if turn.only_skus is not None or turn.excluded_skus is not None:
            if offer:
                _reduce_completed(state, turn, offer)
            for field in ("only_skus", "excluded_skus"):
                value = getattr(turn, field)
                if value is not None:
                    state[field] = sorted(set(value))
            state.update(offer=None, phase="request", settled_receipts=[])
            return {"action": "refresh", "reason": "confirm_updated_product_constraints"}
        if not offer or turn.offer_id != offer["id"] or now >= offer["expires_at"]:
            return {"action": "refresh", "reason": "confirm_current_offer"}
        if turn.kind == "decline":
            result = {"action": "close", "reason": "declined"}
            if not state.get("settled_receipts"):
                result.update(closed_offer=offer, as_of=now)
            state.update(phase="declined", offer=None)
            return result
        if turn.kind == "accept":
            return _accept(store, market, now, stock, state)
        return _counter(store, turn, market, now, stock, state)

    exact = turn.only_skus[0] if turn.only_skus and len(turn.only_skus) == 1 else ""
    product = turn.product or state.get("product") or exact
    different = bool(turn.product and normalize(turn.product) != normalize(state.get("product", "")))
    if different or state.get("phase") in {"declined", "completed"}:
        state.clear()
        offer = None
    fields = ("product", "form", "qty", "budget", "need_by", "only_skus", "excluded_skus")
    before = tuple(state.get(field) for field in fields)
    form = turn.form or detect_form(turn.product) or state.get("form")
    state.update(
        product=product, form=form, qty=turn.qty or state.get("qty", 1),
        budget=turn.budget or state.get("budget"), need_by=turn.need_by or state.get("need_by"),
    )
    for field in ("only_skus", "excluded_skus"):
        value = getattr(turn, field)
        if value is not None:
            state[field] = sorted(set(value))
    unchanged = before == tuple(state.get(field) for field in fields)
    if offer and not unchanged:
        _reduce_completed(state, turn, offer)
        state.update(offer=None, phase="request", settled_receipts=[])
        offer = None
    prior = store.intent_for(normalize(product))
    if prior and not form:
        state["segment"] = prior[0]
        return _ask(state, prior[1], prior[2])
    state["segment"] = prior[0] if prior else "unspecified"
    if not product:
        return _ask(state, "찾으시는 상품이나 용도를 알려주시겠어요?")
    verified = store.purchase_preferences(market.epoch, turn.verified_buyer, now)
    if offer and unchanged and now < offer["expires_at"]:
        return {"action": "offer", "offer": offer}
    if offer and state.get("settled_receipts"):
        _reduce_completed(state, turn, offer)
        state.update(offer=None, phase="request", settled_receipts=[])
    prices = {sku: unit_price * state["qty"] for sku, unit_price in stock.prices.items()}
    budget = state["budget"] if state["budget"] is not None else max(prices.values(), default=0)
    if budget <= 0:
        return {"action": "hold", "reason": "no_remaining_budget_or_price_reference"}
    result = _evaluate(store, turn.event, market, now, stock, state, budget, prices, verified,
                       STANDARD_MAX_DISCOUNT_PCT)
    return _offer(turn, market, now, stock, state, result, concessions=0)


def _ask(state, question, source=None):
    if state.get("asked") == question:
        return {"action": "defer", "reason": "clarification_still_missing"}
    state["asked"] = question
    return {"action": "ask", "question": question, "source": source}


def _reduce_completed(state, turn, offer):
    paid = len(state.get("settled_receipts", []))
    if paid and turn.qty is None:
        state["qty"] = max(1, state["qty"] - paid)
    if paid and turn.budget is None and state["budget"] is not None:
        state["budget"] = max(0, state["budget"] - sum(line["price"] for line in offer["checkouts"][:paid]))


def _evaluate(store, event, market, now, stock, state, budget, prices, preferences, discount):
    allowed = state.get("only_skus")
    excluded = set(state.get("excluded_skus", ()))
    catalog = tuple(item for item in stock.catalog
                    if (allowed is None or item.sku in allowed) and item.sku not in excluded)
    if stock.catalog and not catalog:
        return {"status": "hold", "reason": "no_item_meets_stated_constraints"}
    return advise(
        store, Inquiry(event, state["product"], state["segment"], state["qty"], budget,
                       state.get("need_by") or now, state["form"]), market, now,
        catalog=catalog, lots=stock.lots, prices=prices, hold_values=stock.hold_values,
        evidence_ids=stock.evidence_ids, policy_version=stock.policy_version, stock_observed_at=stock.observed_at,
        stock_valid_until=stock.valid_until, preferred=tuple(row[0] for row in preferences),
        max_discount_pct=discount,
    )


def _offer(turn, market, now, stock, state, result, concessions):
    if result["status"] == "clarify":
        return _ask(state, "상품 이름이나 어떤 용도로 필요한지 조금만 더 알려주시겠어요?")
    if result["status"] != "propose":
        return {"action": result["status"], "reason": result["reason"]}
    oid = hashlib.sha256(json_text((market.epoch, turn.session, turn.event)).encode("utf-8")).hexdigest()[:24]
    expires_at = min(now + OFFER_TTL, market.valid_until, market.closes_at, stock.valid_until)
    if state.get("need_by") is not None:
        expires_at = min(expires_at, state["need_by"])
    if expires_at <= now:
        return {"action": "hold", "reason": "request_deadline_reached"}
    offer = {
        "id": oid, "sku": result["sku"], "price": result["price"], "checkouts": result["checkouts"],
        "expires_at": expires_at,
        "as_of": now, "policy_version": stock.policy_version,
        "evidence_ids": list(stock.evidence_ids),
    }
    state.update(phase="offered", offer=offer, concessions=concessions, settled_receipts=[])
    return {"action": "offer", "offer": offer}


def _counter(store, turn, market, now, stock, state):
    offer, qty = state["offer"], state["qty"]
    reference = stock.prices.get(offer["sku"], 0) * qty
    prior_price = offer["price"]
    if (not reference or state.get("settled_receipts")
            or state["concessions"] >= MAX_CONCESSIONS or turn.bid >= prior_price):
        return {"action": "offer", "offer": offer}
    discount_floor = (reference * (100 - STANDARD_MAX_DISCOUNT_PCT) + 99) // 100
    step_floor = (prior_price * 95 + 99) // 100
    price = max(turn.bid, discount_floor, step_floor)
    price = ((price + qty - 1) // qty) * qty
    if price >= prior_price or (state["budget"] is not None and price > state["budget"]):
        return {"action": "offer", "offer": offer}
    result = _evaluate(store, turn.event, market, now, stock, state, price, {offer["sku"]: price}, (), 0)
    if result["status"] != "propose":
        return {"action": "refresh", "reason": "counter_needs_new_stock_or_margin_check"}
    return _offer(turn, market, now, stock, state, result, concessions=state["concessions"] + 1)


def _accept(store, market, now, stock, state):
    offer = state["offer"]
    if offer["policy_version"] != stock.policy_version:
        return {"action": "refresh", "reason": "policy_changed"}
    validation_deadline = max(now, state.get("need_by") or now)
    first = offer["checkouts"][len(state.get("settled_receipts", []))]
    matching = [lot for lot in stock.lots if lot.unit_id == first["unit"]]
    if (len(matching) != 1 or matching[0].sku != offer["sku"] or matching[0].grade not in {"A", "B", "C"}
            or (matching[0].expires_at is not None and matching[0].expires_at <= validation_deadline)
            or store.reserved_units((first["unit"],))
            or market.net_sale(first["price"]) <= stock.hold_values.get(first["unit"], 0)):
        return {"action": "refresh", "reason": "accepted_unit_needs_recheck"}
    request_ref = f'{offer["id"]}:{first["unit"]}'
    operation_id = "negotiation:" + request_ref
    state.update(phase="accepted", active_operation=operation_id)
    return {
        "action": "reserve_then_checkout", "offer": offer, "checkout": first,
        "request_ref": request_ref, "operation_id": operation_id,
    }

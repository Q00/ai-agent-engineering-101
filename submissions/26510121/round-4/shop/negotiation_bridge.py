"""JSON boundary for shop-owned negotiation state inside a forged adapter."""

from pathlib import Path

from dataclasses import fields

from .negotiation import Stock, Turn, negotiate
from .policy import Item, Lot, Market
from .store import Conflict, Store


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


def remember_checkout(operation_id, checkout_jwt):
    return prepare_store().save_checkout_delivery(operation_id, checkout_jwt)


def record_verified_settlement(*, epoch, session, operation_id, receipt, cash_delta, confirmed_at, verified_buyer=None):
    """Use only receipts and payer identity verified by the market adapter."""
    store = prepare_store()
    if not store.is_negotiated_sale(epoch, session, operation_id):
        raise Conflict("settlement does not match the negotiation and operation")
    store.complete(operation_id, receipt, cash_delta, confirmed_at)
    return store.settle_negotiation(epoch, session, receipt, verified_buyer)

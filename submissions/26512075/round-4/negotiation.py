import base64
import binascii
import hashlib
import json
import re
import time
from dataclasses import dataclass

ID = re.compile(r"[A-Za-z0-9_.:-]{1,96}")
ADDRESS = re.compile(r"0x[0-9a-f]{40}")
MAX_PRICE = 10**12


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def reply(code, state="rejected", **data):
    return {"reply": code, "state": state, "data": {"code": code, **data}}


def identifier(value):
    return isinstance(value, str) and ID.fullmatch(value) is not None


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def recovered_signer(payload, encoded):
    from eth_account import Account
    from eth_account.messages import encode_defunct
    from eth_keys.exceptions import BadSignature

    try:
        if not isinstance(encoded, str) or len(encoded) != 88:
            return None
        signature = base64.b64decode(encoded, validate=True)
        if len(signature) != 65:
            return None
        return Account.recover_message(
            encode_defunct(primitive=canonical(payload)), signature=signature
        ).lower()
    except (ValueError, TypeError, binascii.Error, BadSignature):
        return None


def verified(payload, encoded, buyer):
    return bool(buyer) and recovered_signer(payload, encoded) == buyer


@dataclass(frozen=True)
class Product:
    unit_cost: int
    stock: int
    ask_unit_price: int


def net(total, channel):
    if channel == "agent":
        return total - (total + 99) // 100 - 210
    return total


def floor_total(cost, channel):
    bps = 1180 if channel == "agent" else 1100
    required_net = (cost * (10_000 + bps) + 9_999) // 10_000
    if channel == "agent":
        return ((required_net + 210) * 100 + 98) // 99
    return required_net


def decision(product, quantity, unit_price, channel):
    if product is None:
        return reply("unknown_sku")
    if quantity > product.stock:
        return reply("insufficient_stock")
    minimum = floor_total(product.unit_cost * quantity, channel)
    if unit_price * quantity < minimum:
        return reply("below_floor")
    target = max(product.ask_unit_price, (minimum + quantity - 1) // quantity)
    if unit_price < target:
        return reply("counter", "input_required", unit_price=target)
    return reply("review", "input_required")


class Negotiator:
    def __init__(self, store, market, chain_id, seller, *, clock=time.time):
        self.store = store
        self.market = market
        self.chain_id = chain_id
        self.seller = seller
        self.clock = clock

    def handle(self, args):
        data = args.get("data")
        if not isinstance(data, dict) or data.get("protocol") != "r4-negotiation/1":
            return reply("unsupported_protocol")
        task, context = args.get("task_id"), args.get("context_id")
        sku, qty, price = (data.get(key) for key in ("sku", "quantity", "unit_price"))
        if not all(identifier(value) for value in (task, context, sku)):
            return reply("invalid_identifier")
        if not integer(qty, 1, 1000) or not integer(price, 1, MAX_PRICE):
            return reply("invalid_quantity_or_price")

        try:
            if data.get("action") == "quote":
                # A2A is always assessed at the agent floor, regardless of claimed role.
                return decision(self.store.product(sku), qty, price, "agent")
            if data.get("action") != "reserve":
                return reply("unsupported_action")
            trade, buyer, expiry = (data.get(key) for key in ("trade_id", "buyer", "expires_at"))
            if (not identifier(trade) or not isinstance(buyer, str)
                    or not ADDRESS.fullmatch(buyer) or not integer(expiry, 1, 2**53 - 1)):
                return reply("invalid_authorization")
            payload = dict(
                protocol="r4-negotiation/1", action="reserve", round=4,
                market=self.market, chain_id=self.chain_id, seller=self.seller,
                buyer=buyer, expires_at=expiry, trade_id=trade, task_id=task,
                context_id=context, sku=sku, quantity=qty, unit_price=price,
            )
            if not verified(payload, data.get("signature"), buyer):
                return reply("invalid_signature")
            fingerprint = hashlib.sha256(canonical(payload)).hexdigest()
            return self.store.reserve(payload, fingerprint, self.clock)
        except TimeoutError:
            return reply("storage_unavailable", "input_required")










"""Negotiation between a seller agent and a user agent, and the sealed contract (meshkit.transaction-contract/v1).

The seller is my Round 4 shop (yeonsong2): the items, list prices and costs are the units it really stocked on
2026-11-29. Both agents are rules, not models, so a third party can replay the talk from the record alone.
The sealed wrapper {body, hash, auth_tags} is what mock_payment.py reads; nothing after sealing edits the body.
"""
import hashlib, hmac, time, uuid
from mock_payment import canonical, digest, FEE_RATE

SCHEMA = "meshkit.transaction-contract/v1"
SELLER, BUYER = "yeonsong2", "user-agent"
PARTY_KEYS = {"seller": b"week13-demo-seller-key", "buyer": b"week13-demo-buyer-key"}   # demo HMAC keys, like PLATFORM_SECRET
STOCK = {   # sku: (name, list price, the shop's unit cost) from the shop's inventory on 2026-11-29
    "G0011e806": ("소화가잘되는우유 오리지널 190ML 24팩", 23230, 14069),
    "G006cebbb": ("반디룸 양털토퍼 차박토퍼 S", 29900, 18315),
    "G58b20aad": ("LG G4 27G411BW 27인치 모니터", 300000, 207000),
}


def seller_floor(cost):
    """Never below cost plus the platform's 3 % fee on the price: floor x (1 - fee) >= cost."""
    return -(-cost // (1 - FEE_RATE)) if isinstance(cost, float) else int(cost / (1 - FEE_RATE)) + 1


def negotiate(sku, qty, budget_per_unit, max_turns=40):
    """Unit-price haggling. Seller opens at list and concedes 4 % a turn down to its floor; the user opens at 70 %
    of list and raises 6 % a turn up to its budget. Agreement when the bid reaches the ask. Returns
    {"messages", "agreement" or None, "turns"} — a failed talk is kept too (it counts as a discarded attempt)."""
    name, list_price, cost = STOCK[sku]
    floor, ask, bid = seller_floor(cost), list_price, min(budget_per_unit, int(list_price * 0.7))
    messages = []
    for turn in range(max_turns):
        messages.append({"turn": turn, "from": SELLER, "ask": ask})
        if bid >= ask:
            price = ask
            messages.append({"turn": turn, "from": BUYER, "accept": price})
            agreement = {"sku": sku, "item": name, "qty": qty, "unit_price": price, "total": price * qty,
                         "currency": "credits", "seller": SELLER, "buyer": BUYER, "agreed_turn": turn}
            return {"messages": messages, "agreement": agreement, "turns": turn + 1}
        messages.append({"turn": turn, "from": BUYER, "bid": bid})
        new_ask, new_bid = max(floor, int(ask * 0.96)), min(budget_per_unit, int(bid * 1.06))
        if new_ask == ask and new_bid == bid:                     # neither side can move: no deal
            break
        ask, bid = new_ask, new_bid
    messages.append({"from": SELLER, "walk": True, "reason": f"floor {floor} above the user's budget {budget_per_unit}"})
    return {"messages": messages, "agreement": None, "turns": len(messages)}


def seal(agreement, negotiation_hash):
    """The contract wrapper. body is canonical and hashed; each party tags the hash with its key (integrity and
    'a key holder agreed', not non-repudiation — the same caveat as the platform tag in mock_payment.py)."""
    body = {"schema": SCHEMA, "contract_id": "ctr-" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + uuid.uuid4().hex[:6],
            "parties": {"seller": agreement["seller"], "buyer": agreement["buyer"]},
            "offer": {"sku": agreement["sku"], "item": agreement["item"], "qty": agreement["qty"],
                      "unit_price": agreement["unit_price"], "total": agreement["total"], "currency": "credits"},
            "negotiation_hash": negotiation_hash, "created_at": time.time()}
    h = digest(body)
    tags = {p: hmac.new(k, h.encode(), hashlib.sha256).hexdigest() for p, k in PARTY_KEYS.items()}
    return {"body": body, "hash": h, "auth_tags": tags}


def tags_ok(wrapper):
    h = wrapper["hash"]
    return digest(wrapper["body"]) == h and all(
        hmac.compare_digest(wrapper["auth_tags"].get(p, ""), hmac.new(k, h.encode(), hashlib.sha256).hexdigest())
        for p, k in PARTY_KEYS.items())

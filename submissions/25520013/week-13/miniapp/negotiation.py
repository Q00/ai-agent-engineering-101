"""Step 1: a user agent and a seller agent haggle with alternating offers (seeded, rule-based)."""

from .common import digest


def negotiate(
    rng,
    clock,
    *,
    buyer,
    seller,
    item,
    list_price,
    seller_floor,
    buyer_open,
    buyer_max,
    max_rounds=8,
):
    """Alternating concessions. Each side moves a seeded 15-35% of the gap per turn.

    A side accepts the other's standing price once the gap is within 3% of the list price and
    the price is inside its private reservation price (seller_floor, buyer_max). Reservation
    prices bound the offers but are not written to the agreement. Returns None if no deal.
    """
    accept_gap = round(list_price * 0.03)
    ask, bid = list_price, None
    turns = [{"by": seller, "type": "ask", "price": ask, "at": clock.tick()}]
    price = None
    for _ in range(max_rounds):
        if bid is not None and ask <= buyer_max and ask - bid <= accept_gap:
            price, closer = ask, buyer
            break
        if bid is None:
            bid = buyer_open
        else:
            bid = min(buyer_max, ask, bid + round((ask - bid) * rng.uniform(0.15, 0.35)))
        turns.append({"by": buyer, "type": "bid", "price": bid, "at": clock.tick()})
        if bid >= seller_floor and ask - bid <= accept_gap:
            price, closer = bid, seller
            break
        ask = max(seller_floor, ask - round((ask - bid) * rng.uniform(0.15, 0.35)))
        turns.append({"by": seller, "type": "ask", "price": ask, "at": clock.tick()})
    if price is None:
        return None
    turns.append({"by": closer, "type": "accept", "price": price, "at": clock.tick()})
    agreement = {
        "kind": "negotiation-agreement",
        "buyer": buyer,
        "seller": seller,
        "item": item,
        "list_price": list_price,
        "agreed_unit_price": price,
        "qty": item["qty"],
        "agreed_total": price * item["qty"],
        "turns": turns,
        "rounds": sum(1 for t in turns if t["type"] == "bid"),
        "text": f"{buyer}와 {seller}는 {item['name']} {item['qty']}개를 개당 {price:,} credits, 합계 {price * item['qty']:,} credits에 거래하기로 합의한다.",
    }
    agreement["agreement_hash"] = digest(
        {k: v for k, v in agreement.items() if k != "agreement_hash"}
    )
    return agreement

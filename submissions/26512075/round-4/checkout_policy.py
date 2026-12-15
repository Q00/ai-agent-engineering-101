"""Price check for a Round 4 seller tool to call at the point of signing."""


def credits(value, name):
    if type(value) is not int or value < 0:
        raise ValueError(f"{name} must be a verified nonnegative integer")
    return value


def validate_checkout(payload, inventory_unit, buyer_type, fee_bps, seller_network_fee):
    """Caller supplies the shop's inventory record and verified, route-specific fees.

    seller_network_fee is the seller's share in credits (not the total network fee).
    """
    if buyer_type not in ("customer", "agent"):
        raise ValueError("unverified buyer type")
    if not isinstance(inventory_unit, dict) or not isinstance(payload, dict):
        raise ValueError("missing inventory or checkout")
    if (not inventory_unit.get("unit") or payload.get("unit") != inventory_unit["unit"]
            or not inventory_unit.get("sku") or payload.get("item") != inventory_unit["sku"]
            or payload.get("currency") != "credits"):
        raise ValueError("checkout does not match inventory unit, SKU or currency")

    cost = credits(inventory_unit.get("cost"), "unit cost")
    price = credits(payload.get("price"), "checkout price")
    rate = credits(fee_bps, "seller fee in basis points")
    network_fee = credits(seller_network_fee, "seller network fee")
    if rate >= 10_000 or price == 0:
        raise ValueError("invalid seller fee or zero checkout price")

    profit = price - price * rate // 10_000 - network_fee - cost
    target_bps = 1100 if buyer_type == "customer" else 1180
    if profit * 10_000 < cost * target_bps:
        raise ValueError("checkout price is below the minimum profit target")


def sign_checkout(kit, payload, inventory_unit, buyer_type, fee_bps, seller_network_fee):
    validate_checkout(payload, inventory_unit, buyer_type, fee_bps, seller_network_fee)
    return kit.sign_jwt(payload, "shop")

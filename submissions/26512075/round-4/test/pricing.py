"""Offline reference model for the STRATEGY.md floor, in integer credits."""


def minimum_price(cost, buyer, *, fee_bps=100, network_cost=420):
    """Use the total purchase cost for the units in this offer."""
    if cost < 0:
        raise ValueError("cost must be nonnegative")
    if buyer == "customer":
        return (111 * cost + 99) // 100
    if buyer != "agent":
        raise ValueError("buyer type must be verified")
    if not 0 <= fee_bps < 10_000 or network_cost < 0:
        raise ValueError("invalid settlement fees")

    required = (1118 * cost + 999) // 1000 + network_cost // 2
    price = required
    while True:
        # A higher quote can increase the fee. Add only the missing credits.
        shortfall = required - (price - price * fee_bps // 10_000)
        if shortfall == 0:
            return price
        price += shortfall

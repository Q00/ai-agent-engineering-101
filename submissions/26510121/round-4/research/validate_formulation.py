"""Check the architecture's cash-flow equations using offline example scenarios.

All demand, timing, and cost inputs are constructed examples. This script is
independent of agent_kit, has no market client, and writes only to stdout.
"""
from dataclasses import dataclass
from fractions import Fraction
import json


@dataclass(frozen=True)
class Terms:
    bps: int = 100
    network_fee: int = 420
    daily_storage: Fraction = Fraction(12, 100)

    def seller_cash(self, price):
        return price - price * self.bps // 10_000 - self.network_fee // 2


@dataclass(frozen=True)
class Scenario:
    weight: Fraction
    sale_hours: tuple[int, ...]


@dataclass(frozen=True)
class Lot:
    unit_cost: int
    price: int
    gas: int
    expected_refund_per_sale: int = 0
    kind: str = "food"


def delta_cash(quantity, existing, lot, scenario, horizon_hours, terms):
    """New units add sales only after the comparable existing units are used."""
    if not quantity:
        return Fraction(0)
    hours = sorted(t for t in scenario.sale_hours if t < horizon_hours)
    incremental_sales = hours[existing:existing + quantity]
    net_receipts = len(incremental_sales) * (terms.seller_cash(lot.price) - lot.expected_refund_per_sale)
    storage = Fraction(0)
    if lot.kind == "goods":
        holding_hours = sum(incremental_sales) + (quantity - len(incremental_sales)) * horizon_hours
        storage = lot.unit_cost * terms.daily_storage * holding_hours / 24
    return net_receipts - quantity * lot.unit_cost - lot.gas - storage


def evaluate(quantity, existing, lot, scenarios, horizon_hours, terms, downside_weight=Fraction(1, 2)):
    if sum(s.weight for s in scenarios) != 1 or any(s.weight < 0 for s in scenarios):
        raise ValueError("scenario weights must be nonnegative and sum to one")
    changes = [delta_cash(quantity, existing, lot, s, horizon_hours, terms) for s in scenarios]
    expected = sum(s.weight * value for s, value in zip(scenarios, changes))
    downside = sum(s.weight * max(0, -value) for s, value in zip(scenarios, changes))
    return {
        "quantity": quantity,
        "cash_change_by_scenario": [float(value) for value in changes],
        "expected_change": float(expected),
        "expected_downside": float(downside),
        "objective": float(expected - downside_weight * downside),
    }


def example_quantities(existing, lot, scenarios, horizon_hours, terms):
    values = [evaluate(q, existing, lot, scenarios, horizon_hours, terms) for q in range(4)]
    return {"chosen": max(values, key=lambda x: (x["objective"], -x["quantity"]))["quantity"], "choices": values}


def main():
    standard = Terms()
    assert standard.seller_cash(100_000) == 98_790
    assert standard.seller_cash(12_345) == 12_012  # floor the 1% charge
    scenarios = (
        Scenario(Fraction(1, 5), ()),
        Scenario(Fraction(3, 5), (2,)),
        Scenario(Fraction(1, 5), (1, 3, 4)),
    )
    lot = Lot(10_000, 18_000, 100)
    normal = example_quantities(0, lot, scenarios, 6, standard)
    already_stocked = example_quantities(1, lot, scenarios, 6, standard)
    closing = example_quantities(0, lot, scenarios, 2, standard)
    high_fee = example_quantities(0, lot, scenarios, 6, Terms(bps=2_500))
    assert normal["chosen"] == 1
    assert already_stocked["chosen"] == closing["chosen"] == high_fee["chosen"] == 0
    assert normal["choices"][1]["cash_change_by_scenario"] == [-10_100, 7_510, 7_510]
    assert normal["choices"][1]["objective"] == 2_978

    # Existing dues are payable from the wallet even when they are already in accounting.
    available, quote, gas, reserve = 80_000, 74_000, 250, 8_000
    assert quote + gas + reserve > available

    # Food has no holding charge in this illustration. Goods cost 0.5% per hour.
    no_sale = Scenario(Fraction(1), ())
    goods = Lot(100_000, 160_000, 100, kind="goods")
    assert delta_cash(1, 0, goods, no_sale, 48, standard) == -124_100
    assert delta_cash(1, 0, goods, no_sale, 48, Terms(daily_storage=Fraction(1, 100))) == -102_100

    # A previously purchased unit can be sold below acquisition cost near close.
    liquidation_price = 9_000
    liquidation_cash = standard.seller_cash(liquidation_price)
    assert liquidation_price < lot.unit_cost and liquidation_cash == 8_700 and liquidation_cash > 0

    # Unsold units recover zero cash in the provisional terminal objective.
    assert delta_cash(1, 0, lot, no_sale, 6, standard) == -10_100
    print(json.dumps({
        "scope": "constructed scenarios, no live execution, no estimate of ranking",
        "base": normal,
        "existing_inventory": already_stocked,
        "short_sale_window": closing,
        "fee_change": high_fee,
        "goods_storage_48h": {"round3_style": 2_000, "round4_public_default": 24_000},
        "cash_cap_rejects_quote": True,
        "liquidation_cash": liquidation_cash,
        "fee_floor_checked": True,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

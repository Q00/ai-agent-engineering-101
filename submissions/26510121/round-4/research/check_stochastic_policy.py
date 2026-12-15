"""Exact two-state inventory example for stationary vs terminal-cash control."""

from fractions import Fraction
import json


def run(horizon, p=Fraction(2, 5), cost=10_000, receipt=18_000):
    optimal = [Fraction(0), Fraction(0)]
    fill_always = optimal.copy()
    rows = []
    for periods in range(1, horizon + 1):
        sell_and_continue = p * (receipt + optimal[0]) + (1 - p) * optimal[1]
        buy, wait = sell_and_continue - cost, optimal[0]
        optimal = [max(buy, wait), sell_and_continue]

        fill_cash = p * (receipt + fill_always[0]) + (1 - p) * fill_always[1]
        fill_always = [fill_cash - cost, fill_cash]
        rows.append({
            "periods_remaining": periods,
            "empty_stock_action": "buy" if buy > wait else "wait",
            "optimized_expected_cash": float(optimal[0]),
            "always_fill_expected_cash": float(fill_always[0]),
        })
    return {
        "scope": "constructed instance; no market calls, fitting or forecasts",
        "stationary_fill_policy": {
            "empty_probability": float(p),
            "in_stock_probability": float(1 - p),
            "average_cash_per_period": float(p * (receipt - cost)),
        },
        "comparison_from_empty_stock": rows,
    }


if __name__ == "__main__":
    result = run(4)
    one, two = result["comparison_from_empty_stock"][:2]
    assert result["stationary_fill_policy"]["average_cash_per_period"] == 3200
    assert one["empty_stock_action"] == "wait" and one["always_fill_expected_cash"] == -2800
    assert two["empty_stock_action"] == "buy" and two["optimized_expected_cash"] == 1520
    assert two["always_fill_expected_cash"] == 400
    print(json.dumps(result, indent=2))

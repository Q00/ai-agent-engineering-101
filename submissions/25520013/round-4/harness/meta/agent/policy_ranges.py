"""Owner-maintained defaults and inclusive bounds for shop decision values."""
import math

RICE_C_CAP_RANGE = {"G08f8a849": (6, 0, 6)}


def food_c_cap_errors(policy):
    if "food_c_cap" not in policy:
        return []
    cap = policy["food_c_cap"]
    if not isinstance(cap, dict) or cap.keys() != RICE_C_CAP_RANGE.keys():
        return ["food_c_cap must contain only the 5 kg rice SKU"]
    for sku, value in cap.items():
        _, minimum, maximum = RICE_C_CAP_RANGE[sku]
        if type(value) is not int or not minimum <= value <= maximum:
            return [f"food_c_cap for {sku} is outside its allowed range"]
    return []

# Default, lower, upper. Integer defaults require integer edits.
RANGES = {
    "food_floor_multiple": (1.03, 1.03, 1.15),
    "food_floor_add": (300, 300, 1000),
    # Expiry8 is the sole below-floor food branch. Edits may only narrow its 8-hour window.
    "food_expiry_hours": (8, 0, 8),
    "purchase_price_stat": ("p25", ("p25", "median")),
    "price_stat": ("p25", ("p25", "median")),
    "price_min_samples": (2, 2, 12),
    "regular_margin": (0, 0, 2000),  # strict >; zero margin is never accepted
    "trial_margin": (300, 1, 3000),
    "purchase_margin": (500, 1, 5000),
    "food_quote_factor": (.97, .90, 1.0),
    "margin_grade_b_factor": (.85, .65, .95),
    "margin_grade_a_factor": (.75, .55, .90),
    "normal_restock_cap": (4, 1, 12),
    "anchor_restock_cap": (8, 1, 12),
    "demand_restock_cap": (10, 1, 12),
    "miss_trial_limit": (4, 2, 6),
    "quote_cooldown_s": (7200, 3600, 14400),
    "quote_cooldown_windows": (2, 1, 4),
    "list_price_factor": (.95, .80, 1.0),
    "formula_cost_multiple": (1.25, 1.0, 1.50),
    "formula_cost_add": (420, 300, 1200),
    "formula_cost_min_add": (800, 300, 1500),
    "goods_c_max_cost": (20000, 1, 20000),
    "goods_clear_after_days": (2, 2, 2),
    "goods_clear_daily_drop": (.12, .05, .12),
    "goods_clear_min_fraction": (.40, .40, .85),
    "goods_clear_long_days": (7, 7, 14),
    "goods_clear_long_min_fraction": (.10, .10, .40),
    "card_food_min_hours": (6, 6, 24),
    "card_product_limit": (8, 1, 8),
    "forum_cooldown_s": (300, 300, 3600),
    "forum_stock_cooldown_s": (7200, 1200, 21600),
    "forum_repeat_s": (21600, 7200, 86400),
    "forum_food_min_s": (21600, 21600, 86400),
    "forum_stock_line_limit": (3, 1, 3),
}


def defaults():
    return {key: spec[0] for key, spec in RANGES.items()}


def errors(values):
    # Older policy snapshots use defaults for these newer settings.
    required = RANGES.keys() - {"goods_clear_long_days", "goods_clear_long_min_fraction", "miss_trial_limit", "goods_c_max_cost"}
    if not isinstance(values, dict) or not required <= values.keys() <= RANGES.keys():
        return ["thresholds must contain exactly the declared policy keys"]
    bad = []
    for key, value in values.items():
        default, *bounds = RANGES[key]
        if isinstance(default, str):
            valid = isinstance(value, str) and value in bounds[0]
        else:
            types = (int,) if type(default) is int else (int, float)
            valid = type(value) in types and bounds[0] <= value <= bounds[1] and math.isfinite(value)
        if not valid:
            bad.append(f"{key} is outside its allowed range")
    return bad

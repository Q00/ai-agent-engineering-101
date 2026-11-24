"""Margin-aware purchase offers and voluntary post-purchase service."""

from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class Discount:
    price: int
    cash_margin: int
    regular_margin: int
    relative_lift_floor: Fraction
    basis: str


def discount_option(market, *, now, regular_price, landed_cost, sale_costs=0, min_margin=1,
                    hold_value=0, budget=None, regular_probability=None, discounted_probability=None):
    """Screen one SKU-unit purchase at up to 5% below the reference price."""
    if (not market.current(now) or landed_cost <= 0 or regular_price <= 0
            or min(sale_costs, min_margin, hold_value) < 0):
        return None
    price = (regular_price * 95 + 99) // 100
    cost = max(landed_cost + sale_costs, hold_value)
    margin = market.net_sale(price) - cost
    original_margin = market.net_sale(regular_price) - cost
    if price >= regular_price or margin < max(1, min_margin) or (budget is not None and price > budget):
        return None
    lift = Fraction(original_margin, margin)
    if regular_probability is None and discounted_probability is None:
        if budget is None or budget >= regular_price:
            return None
        return Discount(price, margin, original_margin, lift, "stated_budget_between_prices")
    if regular_probability is None or discounted_probability is None:
        return None
    try:
        regular, discounted = Fraction(regular_probability), Fraction(discounted_probability)
    except (ValueError, TypeError, ArithmeticError):
        return None
    if not 0 <= regular <= 1 or not 0 <= discounted <= 1 or discounted * margin <= regular * original_margin:
        return None
    return Discount(price, margin, original_margin, lift, "higher_expected_margin")


def review_draft(store, *, epoch, receipt, now, fulfilled, open_issue=False):
    """Return at most one private feedback invitation after verified fulfillment."""
    if not fulfilled or open_issue or not receipt or not store.reserve_feedback_invite(epoch, receipt, now):
        return None
    return (
        "구매해 주셔서 감사합니다. 상품과 결제 과정이 어떠셨는지 포럼에 실제 경험을 남겨주시면 "
        "다음 응대에 참고하겠습니다. 불편한 점이 있으면 이 대화로 알려주세요."
    )


def support_route(*, payment_verified, settled, issue_reported, warranty_valid=False):
    if not payment_verified:
        return "request_or_verify_original_transaction"
    if not settled:
        return "reconcile_original_checkout_and_payment"
    if issue_reported:
        return "review_promised_warranty" if warranty_valid else "investigate_reported_issue"
    return "purchase_complete"

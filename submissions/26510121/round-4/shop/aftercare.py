"""Margin-aware purchase offers and voluntary post-purchase service."""

from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import re

from .store import Conflict, json_text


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


SUPPORT_REQUEST = re.compile(r"환불|반품|교환|파손|불량|깨졌|고장|오배송|잘못\s*(?:왔|받)|이중\s*(?:결제|지급)|돈이\s*나갔")
ADDRESS = re.compile(r"0x[0-9a-fA-F]{40}")
GOODWILL_WINDOW = 72 * 3600


def support_acknowledgement(text):
    """A prompt response collects only the reference needed to find the original purchase."""
    if not SUPPORT_REQUEST.search(text) or re.search(r"보증\s*조건|반품\s*가능|환불\s*정책", text):
        return None
    if re.search(r"(?:order|주문)\s*(?:번호|id)\s*[:：]?\s*[\w-]{5,}", text, re.IGNORECASE):
        return None  # Let the official adapter look up the supplied reference in the same conversation.
    return {"reply": "주문 번호를 이 대화에 알려주세요. 원래 결제와 정산 상태부터 확인하고, "
                     "보증이나 환불이 적용되는지 안내하겠습니다.", "state": "input_required"}


@dataclass(frozen=True)
class ReturnEvidence:
    order: str
    verified_buyer: str
    settled_at: int | None
    price: int
    warranty_hours: int | float
    payment_verified: bool
    verified_defect_at: int | None = None
    refund_tx: str | None = None
    goodwill_promised: bool = False
    return_requested_at: int | None = None
    checkout_id: str | None = None


@dataclass(frozen=True)
class ReturnPlan:
    action: str
    order: str
    credits: int = 0
    recipient: str | None = None


def return_plan(evidence, *, now):
    """Classify independently verified market and chain facts before any refund is considered."""
    order = evidence.order
    if (not order or evidence.payment_verified is not True or not isinstance(evidence.verified_buyer, str)
            or not ADDRESS.fullmatch(evidence.verified_buyer)):
        return ReturnPlan("verify_original_order_and_payment", order)
    if evidence.refund_tx:
        return ReturnPlan("reconcile_existing_refund", order)
    if evidence.settled_at is None:
        return ReturnPlan("reconcile_paid_unsettled", order)
    if (type(evidence.price) is not int or evidence.price <= 0 or type(evidence.settled_at) is not int
            or not 0 <= evidence.settled_at <= now
            or type(evidence.warranty_hours) not in (int, float) or not 0 <= evidence.warranty_hours <= 72):
        return ReturnPlan("verify_original_settlement", order)
    defect = evidence.verified_defect_at
    if (evidence.warranty_hours > 0 and type(defect) is int and evidence.settled_at <= defect <= now
            and defect - evidence.settled_at <= evidence.warranty_hours * 3600):
        return ReturnPlan("eligible_warranty_refund", order, evidence.price, evidence.verified_buyer)
    requested = evidence.return_requested_at
    if (evidence.goodwill_promised is True and type(requested) is int and evidence.settled_at <= requested <= now
            and requested - evidence.settled_at <= GOODWILL_WINDOW):
        return ReturnPlan("eligible_goodwill_refund", order, evidence.price, evidence.verified_buyer)
    return ReturnPlan("review_reported_return", order)


def claim_warranty_refund(store, evidence, *, epoch, wallet, now, spendable_credits):
    """Reserve one full promised refund per order before the official wallet is called."""
    plan = return_plan(evidence, now=now)
    if plan.action not in {"eligible_warranty_refund", "eligible_goodwill_refund"}:
        return {"action": plan.action}
    op_id = "refund:" + sha256(json_text((epoch, plan.order)).encode("utf-8")).hexdigest()
    existing = store.operation_status(op_id)
    if existing in {"pending", "settled", "released"}:
        return {"action": "reconcile_original_refund", "operation_id": op_id}
    if type(spendable_credits) is not int or spendable_credits < plan.credits:
        return {"action": "refund_needs_liquidity", "operation_id": op_id}
    try:
        if existing is None:
            store.open_operation(op_id, epoch, "refund", wallet, plan.order, now + 90, now)
        if store.pending(op_id, now):
            return {"action": "pay_once", "operation_id": op_id, "credits": plan.credits,
                    "recipient": plan.recipient}
    except Conflict:
        pass
    return {"action": "reconcile_original_refund", "operation_id": op_id}


def warranty_option(market, *, now, price, landed_cost, payment_cost=0, expected_break_rate,
                    ordinary_conversion, covered_conversion):
    """Offer coverage only when measured lift covers both expected payout and processing cost."""
    if not market.current(now) or type(price) is not int or type(landed_cost) is not int or type(payment_cost) is not int:
        return False
    margin = market.net_sale(price) - landed_cost
    if price <= 0 or landed_cost <= 0 or payment_cost < 0 or margin <= 0:
        return False
    try:
        risk, base, covered = map(Fraction, (expected_break_rate, ordinary_conversion, covered_conversion))
    except (TypeError, ValueError, ArithmeticError):
        return False
    return (all(0 <= value <= 1 for value in (risk, base, covered))
            and covered * (margin - risk * (price + payment_cost)) > base * margin)


def refund_campaign_ready(market, *, now, exposure, new_offer_prices, payout_ready, service_until, last_sale_at=None):
    """Reserve enough cash for full merchandise-price refunds on all active promises."""
    prices = tuple(new_offer_prices)
    last_sale_at = now if last_sale_at is None else last_sale_at
    if (not market.current(now) or payout_ready is not True or type(service_until) is not int
            or type(last_sale_at) is not int or last_sale_at < now
            or service_until < last_sale_at + GOODWILL_WINDOW or type(exposure) is not int or exposure < 0
            or not prices or any(type(price) is not int or price <= 0 for price in prices)):
        return False
    return market.cash - market.committed_cash - market.cash_reserve >= exposure + sum(prices)


def record_goodwill_checkout(store, *, epoch, checkout_id, price, now):
    """Persist the explicit customer promise against the shop's own signed checkout ID."""
    if (not isinstance(checkout_id, str) or not 1 <= len(checkout_id) <= 120
            or type(price) is not int or price <= 0 or type(now) is not int or now < 0):
        raise ValueError("invalid checkout promise")
    old = store.observation(epoch, "goodwill_checkout", checkout_id, now)
    if old is not None:
        if old["price"] != price:
            raise Conflict("existing checkout promise has a different price")
        return False
    return store.observe(epoch, "goodwill_checkout", checkout_id, now, now, {"price": price})

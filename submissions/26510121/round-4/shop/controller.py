"""One decision boundary for catalog, memory, role proposals and forecasts."""

from dataclasses import dataclass

from .policy import choose_sale, match_catalog


@dataclass(frozen=True)
class Inquiry:
    decision_id: str
    text: str
    segment: str
    qty: int
    total_budget: int | None
    need_by: int
    form: str | None = None


def advise(store, inquiry, market, now, *, catalog, lots, prices, hold_values, evidence_ids,
           policy_version, stock_observed_at, stock_valid_until):
    """Evaluate a bounded request with external facts supplied by the caller."""
    decision = {
        "decision_id": inquiry.decision_id, "as_of": now, "rule_epoch": market.epoch,
        "policy_version": policy_version, "evidence_ids": list(evidence_ids),
    }
    if not inquiry.decision_id or not policy_version or not decision["evidence_ids"]:
        raise ValueError("decision provenance required")
    if not market.current(now) or not 0 <= stock_observed_at <= now < stock_valid_until:
        return dict(decision, status="refresh", reason="stale_or_closed")
    if inquiry.total_budget is None:
        return dict(decision, status="clarify", reason="budget")
    candidates = match_catalog(inquiry.text, catalog, inquiry.form)
    if not candidates:
        return dict(decision, status="clarify", reason="product")
    eligible = {}
    for lot in lots:
        if lot.sku not in candidates:
            continue
        if eligible.setdefault(lot.unit_id, lot) != lot:
            return dict(decision, status="refresh", reason="inconsistent_inventory")
        if len(eligible) > 500:
            return dict(decision, status="refresh", reason="narrow_inventory_query")
    reservations = store.reserved_units(eligible)
    sale = choose_sale(
        market=market, now=now, need_by=inquiry.need_by, qty=inquiry.qty, budget=inquiry.total_budget,
        candidates=candidates, lots=eligible.values(), prices=prices, hold_values=hold_values, reserved=reservations,
        counts=lambda sku, price: store.counts(
            market.epoch, inquiry.segment, sku, price, inquiry.qty, now, max(0, now - 7 * 86_400),
        ),
    )
    if sale is None:
        return dict(decision, status="hold", reason="no_feasible_positive_bundle")
    return dict(
        decision, status="propose", sku=sale.sku, units=sale.unit_ids, price=sale.price,
        expected_cash_delta=str(sale.expected_value), lower_cash_delta=str(sale.lower_value),
        mature_offers=sale.sample,
    )

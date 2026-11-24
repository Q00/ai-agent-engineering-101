"""Offline examples of Round 4 design contracts, without market or model calls."""

from dataclasses import dataclass, replace
from fractions import Fraction
import json


@dataclass(frozen=True)
class Decision:
    now: int = 100
    expires: int = 140
    observed_at: int = 95
    max_age: int = 20
    rule_epoch: int = 2
    current_epoch: int = 2
    confirmed_cash: int | None = 80_000
    total_required_cash: int = 75_000
    payment_state: str = "none"


def example_gate(d):
    if d.payment_state in {"submitted", "unknown"}:
        return "reconcile_existing_payment"
    if d.now >= d.expires:
        return "expired"
    if d.current_epoch != d.rule_epoch or d.now - d.observed_at > d.max_age:
        return "refresh_and_replan"
    if d.confirmed_cash is None or d.confirmed_cash < d.total_required_cash:
        return "hold_for_cash"
    return "eligible_for_separate_execution_check"


def example_reward(events, decision_id, mature):
    if not mature:
        return None
    amounts = {}
    for key, original_decision, delta in events:
        if original_decision != decision_id:
            continue
        first = amounts.setdefault(key, delta)
        if first != delta:
            raise ValueError("conflicting amounts for one source event")
    return sum(amounts.values())


def example_capabilities(requests):
    return {(work, schema, permission, epoch) for _name, work, schema, permission, epoch in requests}


def example_context(summary, evidence, maximum_chars):
    """Keep whole evidence records and a cursor rather than truncate serialized JSON."""
    body = {"summary": summary, "evidence": [], "cursor": 0 if evidence else None}
    render = lambda d: json.dumps(d, ensure_ascii=False, separators=(",", ":"))
    if len(render(body)) > maximum_chars:
        raise ValueError("summary too large")
    for i, row in enumerate(evidence):
        candidate = dict(body, evidence=[*body["evidence"], row], cursor=i + 1 if i + 1 < len(evidence) else None)
        if len(render(candidate)) > maximum_chars:
            break
        body = candidate
    return render(body)


def main():
    decision = Decision()
    gates = {
        "usable": example_gate(decision),
        "expired": example_gate(replace(decision, now=140)),
        "stale": example_gate(replace(decision, observed_at=70)),
        "rule_changed": example_gate(replace(decision, current_epoch=3)),
        "unknown_balance": example_gate(replace(decision, confirmed_cash=None)),
        "insufficient_balance": example_gate(replace(decision, confirmed_cash=74_999)),
        "uncertain_payment_after_expiry": example_gate(replace(decision, payment_state="unknown", now=200)),
    }
    assert gates == {
        "usable": "eligible_for_separate_execution_check",
        "expired": "expired",
        "stale": "refresh_and_replan",
        "rule_changed": "refresh_and_replan",
        "unknown_balance": "hold_for_cash",
        "insufficient_balance": "hold_for_cash",
        "uncertain_payment_after_expiry": "reconcile_existing_payment",
    }

    cash_events = [("lot-1", "decision-1", -10_000), ("settled-1", "decision-1", 17_610),
                   ("settled-1", "decision-1", 17_610), ("refund-1", "decision-1", -2_000),
                   ("lot-2", "other-decision", -20_000)]
    assert example_reward(cash_events, "decision-1", mature=False) is None
    assert example_reward(cash_events, "decision-1", mature=True) == 5_610
    try:
        example_reward([*cash_events, ("refund-1", "decision-1", -1_999)], "decision-1", mature=True)
    except ValueError:
        pass
    else:
        raise AssertionError("event mismatch must be investigated")

    candidates = [("inventory", "stock-read", 1, "read", 2), ("fetch_stock", "stock-read", 1, "read", 2),
                  ("write_stock", "stock-read", 1, "write", 2), ("inventory_v3", "stock-read", 1, "read", 3)]
    assert len(example_capabilities(candidates)) == 3
    evidence = [{"id": f"source-{i}", "note": "x" * 60} for i in range(20)]
    rendered = example_context("use verified stock", evidence, maximum_chars=300)
    context = json.loads(rendered)
    assert len(rendered) <= 300 and 0 < context["cursor"] < len(evidence)
    assert context["evidence"] == evidence[:context["cursor"]]

    # A constructed binary example illustrates the incremental value of information.
    low_margin, high_margin = -6_000, 10_000
    expected_before = max(0, Fraction(low_margin + high_margin, 2))
    expected_after = Fraction(max(0, low_margin) + max(0, high_margin), 2)
    gross_value = expected_after - expected_before
    assert (expected_before, expected_after, gross_value) == (2_000, 5_000, 3_000)
    assert gross_value - 400 == 2_600 and gross_value - 3_500 == -500
    print(json.dumps({
        "scope": "offline illustrative contracts; no runtime load test or live forecast",
        "decision_gates": gates,
        "reward_pending_is_not_zero": True,
        "replayed_settlement_net_credits": 5_610,
        "conflicting_source_event_rejected": True,
        "alias_requests_coalesced_permissions_and_epochs_preserved": [len(candidates), 3],
        "summary_chars": len(rendered),
        "remaining_evidence_cursor": context["cursor"],
        "illustrative_information_value_credits": {
            "gross": int(gross_value), "after_low_cost": 2600, "after_high_cost": -500,
        },
    }, indent=2))


if __name__ == "__main__":
    main()

"""Decide when to prepare, quote or reconcile from official restock readings."""

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class Window:
    epoch: str
    server_now: int
    opens_at: int
    closes_at: int
    open: bool
    received_monotonic: float


@dataclass(frozen=True)
class Step:
    action: str
    wake_in: float
    defer_background: bool
    reason: str


def next_step(window, *, epoch, now, staged, pending, retry_at=0,
              lead_seconds=45, opening_guard=5, active_read_age=5):
    """Plan only; a fresh explicit open flag is required to request a quote.

    now and retry_at use the process monotonic clock. A countdown predicts when
    to read again and cannot turn a closed response into purchase permission.
    """
    if not isfinite(now) or not isfinite(retry_at) or min(lead_seconds, opening_guard, active_read_age) <= 0:
        raise ValueError("invalid scheduling time")
    if pending:
        return Step("reconcile", 0, True, "wallet_operation_pending")
    if (
        window is None or window.epoch != epoch
        or not isfinite(window.received_monotonic) or not window.received_monotonic <= now
        or not window.opens_at < window.closes_at
    ):
        return Step("refresh", max(0, retry_at - now), True, "window_unverified")
    age = now - window.received_monotonic
    server_now = window.server_now + age
    to_open = window.opens_at - server_now
    to_close = window.closes_at - server_now
    if to_close <= 0:
        return Step("refresh", max(0, retry_at - now), False, "previous_window_closed")
    if not window.open and to_open > lead_seconds:
        return Step("wait", max(retry_at - now, to_open - lead_seconds), False, "outside_preparation")
    if not staged:
        return Step("prepare", 0, True, "prepare_candidates_and_wallet")
    if retry_at > now:
        return Step("wait", retry_at - now, True, "respect_server_wait")
    if not window.open:
        return Step("refresh", max(0.25, to_open), True, "confirm_open_at_boundary")
    if server_now < window.opens_at or age > active_read_age:
        return Step("refresh", 0, True, "active_window_read_stale")
    if to_close < opening_guard:
        return Step("refresh", to_close, True, "too_late_to_open_new_quote")
    return Step("quote", 0, True, "explicit_open_and_prepared")


def quote_can_pay(*, now, expires_at, p95_seconds, guard_seconds=5, pending=False):
    """Use the quote's own clock for a new payment, even across window close."""
    return (
        not pending and all(map(isfinite, (now, expires_at, p95_seconds, guard_seconds)))
        and min(p95_seconds, guard_seconds) > 0
        and expires_at - now >= p95_seconds + guard_seconds
    )

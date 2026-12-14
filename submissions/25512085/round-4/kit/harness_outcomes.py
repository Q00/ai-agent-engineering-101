"""Read-only interpretation of react.jsonl for the linter and tool transitions."""
import json
import re
from collections import Counter
from typing import NamedTuple

RATE_CODES = {"429", "rate_limited", "http_429", "quote_http_429", "too_many_requests"}
VERIFY_ERRORS = {"batch_verification_failed", "prepayment_verification_failed", "invalid_restock_policy"}
UNSETTLED = {"unresolved_prior_payment", "payment_or_confirmation_unverified", "confirmation_failed"}
FAILURES = ("transport_error", "runtime_error", "business_error")


class Outcome(NamedTuple):
    kind: str
    transport: bool = False
    bought: bool = False


def _positive(value):
    return type(value) in (float, int) and value > 0


def _object(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            obj = json.loads(value)
            if isinstance(obj, dict):
                return obj
        except (ValueError, RecursionError):
            pass
    return {}


def _rate(value):
    return str(value).strip().lower() in RATE_CODES


def _text_result(name, raw):
    text = raw.strip() if isinstance(raw, str) else ""
    if name == "app_say":
        if text == "said" or text.startswith("said; nobody has the app open"):
            return Outcome("success", True)
        if re.fullmatch(r"you spoke up \d+ s ago; wait \d+ s before speaking up again", text):
            return Outcome("rate_limited", True)
        if text == "app_say needs text":
            return Outcome("business_error", True)
    if _rate(text) or re.match(r"^HTTP(?:/\S+)? 429\b", text, re.I):
        return Outcome("rate_limited")
    if re.match(r"^(?:Traceback \(most recent call last\)|\w*(?:Error|Exception):)", text, re.I):
        return Outcome("runtime_error")
    return Outcome("unknown")


def classify(event, name=None):
    """Prefer structured outcomes. Recover per-item evidence omitted by the compact log."""
    name = name or event.get("action")
    raw = event.get("observation")
    full = _object(raw)
    compact = _object(event.get("outcome"))
    obj = {**full, **compact}
    if not obj and not any(key in event for key in ("transport_ok", "error", "exception", "rate_limited")):
        return _text_result(name, raw)
    detail = obj.get("result", obj)
    result = detail if isinstance(detail, dict) else {}
    if compact and isinstance(full.get("result"), dict):
        result = {**full["result"], **result}
    rows = result.get("rows", []) if name == "supply_batch" else []
    valid_rows = isinstance(rows, list) and all(isinstance(r, dict) for r in rows)
    if not valid_rows:
        rows = []
    layers = (event, obj, result)
    transport = obj.get("transport_ok", event.get("transport_ok", obj.get("ok"))) is True
    bought = name == "supply_batch" and (_positive(result.get("confirmed_total_credits"))
                                         or any(r.get("status") == "bought" for r in rows))

    def outcome(kind):
        return Outcome(kind, transport, bought)

    if (_positive(result.get("uncertain_total_credits"))
            or any(str(v.get("blocked")) in UNSETTLED or v.get("status") == "uncertain"
                   for v in (obj, result, *rows))):
        return outcome("uncertain")
    if any(v.get("exception") or v.get("traceback") for v in layers):
        return outcome("runtime_error")
    if any(v.get("transport_ok") is False for v in layers):
        return Outcome("transport_error", False, bought)
    if any(str(v.get("blocked")) in VERIFY_ERRORS or str(v.get("reason")) in VERIFY_ERRORS
           for v in (obj, result, *rows)):
        return outcome("business_error")
    errors = [v["error"] for v in (*layers, *rows) if v.get("error")]
    if any(not _rate(error) for error in errors):
        return outcome("business_error" if transport else "runtime_error")
    if any(r.get("status") == "failed" and not _rate(r.get("reason")) for r in rows):
        return outcome("business_error")
    if errors or any(v.get("rate_limited") is True or any(_rate(v.get(k)) for k in
                    ("status", "status_code", "code", "reason", "blocked")) for v in layers):
        return outcome("rate_limited")
    if obj.get("blocked") or result.get("blocked"):
        return outcome("policy_blocked")
    if obj.get("ok") is False or result.get("ok") is False:
        return outcome("business_error" if transport else "runtime_error")
    if not transport or not valid_rows:
        return outcome("unknown")
    if name == "supply_batch":
        if result.get("ok") is not True:
            return outcome("unknown")
        if not bought:
            if any(_rate(r.get("reason")) or r.get("status") == "rate_limited" for r in rows):
                return outcome("rate_limited")
            if rows and all(r.get("status") == "blocked" for r in rows):
                return outcome("policy_blocked")
            if rows or ("rows" not in result and not full and isinstance(raw, str) and raw):
                # A truncated summary with no payment cannot establish why nothing was bought.
                return outcome("unknown")
    return outcome("success")


class Counts:
    def __init__(self):
        self.totals = Counter()

    def add(self, verdict):
        c = self.totals
        c["calls"] += 1
        c[verdict.kind] += 1
        c["transport_ok"] += int(verdict.transport)
        c["bought"] += int(verdict.bought)

    def report(self):
        c = self.totals
        failed = sum(c[key] for key in FAILURES)
        measured = c["success"] + failed
        return dict(calls=c["calls"], ok=c["success"], fail=failed, measured=measured,
                    transport_ok=c["transport_ok"], bought=c["bought"],
                    policy_blocked=c["policy_blocked"], rate_limited=c["rate_limited"],
                    uncertain=c["uncertain"], unknown=c["unknown"],
                    success_rate=round(100*c["success"]/measured, 1) if measured else None,
                    **{key: c[key] for key in FAILURES})


def result_counts(recent, name):
    counts = Counts()
    for event in recent:
        counts.add(classify(event, name))
    return counts.report()

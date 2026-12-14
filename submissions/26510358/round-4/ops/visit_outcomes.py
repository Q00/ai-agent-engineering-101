"""F-8. Separate the reason for a return day from subsequent support and observed purchases."""
import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
SUPPORT = re.compile(r"재발급|다시.{0,12}발급|서명.{0,20}(?:실패|거절|안 맞|맞지|불일치|오류)|"
                     r"환불.{0,6}(?:해 ?주|요청|못 받)|결제.{0,12}(?:두 번|거절됐|실패했)")
SHOPPING = re.compile(r"찾[고습아는]|필요|재고|사려고|사러|구매하고|있나요|있습니까")
REFERENCE = re.compile(r"(?<![a-zA-Z0-9_-])(?:u|o)-[a-zA-Z0-9]+(?:-[a-zA-Z0-9]+)*(?![a-zA-Z0-9_-])")
DAY = 86400


def _settlements(ledger, skew, now, shop):
    # The desk requests 24 hours and its page limit can yield a shorter window.
    bounds = {"requested_hours": 24, "observed_from": None, "observed_until": None}
    by_buyer = defaultdict(list)
    if type(skew) not in (int, float) or not math.isfinite(skew):
        return by_buyer, bounds
    stamps = []
    for event in ledger:
        ts = event.get("ts")
        if type(ts) not in (float, int) or not 0 <= now - (ts + skew) <= DAY:
            continue
        at = ts + skew
        stamps.append(at)
        d = event.get("data") or {}
        if event.get("kind") == "settle" and d.get("shop") == shop and d.get("buyer"):
            refs = {s for s in (d.get("order"), d.get("unit")) if isinstance(s, str) and s}
            if refs:
                by_buyer[d["buyer"]].append((at, refs))
    if stamps:
        bounds.update(observed_from=min(stamps), observed_until=max(stamps))
    return by_buyer, bounds


def _visit_evidence(messages, recent_quote):
    seen_messages, quotes, help_requests = set(), [], []
    for row in messages:
        at, text, context = row["at"], row["text"], row.get("context_id")
        units = frozenset(c["unit"] for c in row.get("co", []) if c.get("unit"))
        key = (at, context, text, units)
        if key in seen_messages:
            continue
        seen_messages.add(key)
        if SUPPORT.search(text):
            refs = set(REFERENCE.findall(text))
            prior_at, prior_units = recent_quote.get(context, (0, set()))
            # A newly offered item in this reply could be an unrelated alternative.
            # Use the buyer's explicit reference, or a single preceding unit in this conversation.
            if not refs and context and len(prior_units) == 1 and at - prior_at <= DAY:
                refs = prior_units
            orders = {ref for ref in refs if ref.startswith("o-")}
            if orders:
                refs = orders
            if "환불" in text:
                refs = set()  # a sale cannot verify that a refund was issued
            help_requests.append((at, refs))
        if units:
            if context:
                recent_quote[context] = (at, units)
            quotes.append((at, units))
    return quotes, help_requests


def visit_metrics(rows, ledger, skew, now, shop):
    """Count KST days. A settlement must follow a linked inquiry within 24h and before the next visit."""
    visits = defaultdict(lambda: defaultdict(list))
    for row in sorted(rows, key=lambda r: r["at"]):
        buyer, text = row["buyer"], row["text"].strip()
        if not re.search(r"-[0-9a-f]{4}$", buyer or "") or not text or not 0 <= now - row["at"] <= 7 * DAY:
            continue
        day = datetime.fromtimestamp(row["at"], KST).date()
        visits[buyer][day].append(row)
    if not visits:
        return {}

    sales, coverage = _settlements(ledger, skew, now, shop)
    first_purpose = Counter()
    outcomes = Counter()
    support_days = later_only = repeated = in_sample = 0
    returning = 0
    for buyer, days in visits.items():
        recent_quote = {}
        daily = list(days.values())
        returning += len(daily) > 1
        for i, messages in enumerate(daily):
            first = messages[0]["text"]
            quotes, help_requests = _visit_evidence(messages, recent_quote)
            if i == 0:
                continue
            initial_support = bool(SUPPORT.search(first))
            first_purpose["support" if initial_support else "shopping" if SHOPPING.search(first) else "unknown"] += 1
            if help_requests:
                support_days += 1
                later_only += not initial_support
                repeated += len(help_requests) > 1
                last_help = help_requests[-1][0]
                if coverage["observed_from"] is not None and coverage["observed_from"] <= last_help <= coverage["observed_until"]:
                    in_sample += 1
            next_visit = daily[i + 1][0]["at"] if i + 1 < len(daily) else math.inf
            evidence = help_requests[-1:] if help_requests else quotes
            matched = any(asked <= sold <= asked + DAY and sold < next_visit and refs.intersection(sale_refs)
                          for asked, refs in evidence for sold, sale_refs in sales[buyer])
            if help_requests:
                if matched:
                    outcomes["settled_after_last_support"] += 1
                elif len(help_requests) > 1:
                    outcomes["repeated_support_unconfirmed"] += 1
                else:
                    outcomes["support_unconfirmed"] += 1
            elif matched:
                outcomes["settled_without_support"] += 1
            else:
                outcomes["settlement_unconfirmed"] += 1
    return {"unique_buyers": len(visits), "market_households": 500, "return_buyers": returning,
            "return_days": sum(first_purpose.values()), "shopping": first_purpose["shopping"],
            "support": first_purpose["support"], "unknown": first_purpose["unknown"],
            "support_anytime_days": support_days, "support_later_only_days": later_only,
            "repeat_support_days": repeated, "last_support_in_ledger_window_days": in_sample,
            "settlement_ledger": coverage,
            "return_day_outcomes": {k: outcomes[k] for k in ("settled_without_support", "settled_after_last_support",
                                                            "repeated_support_unconfirmed", "support_unconfirmed",
                                                            "settlement_unconfirmed")}}

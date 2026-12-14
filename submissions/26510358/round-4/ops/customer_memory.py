#!/usr/bin/env python3
"""Per-buyer memory on top of buyer_profiles: what the buyer probably feels about us, computed by code, not the LLM.

Why (12-01, week-14): the customers' own house/persona_mind keeps one feeling per shop (-1..+1), rewritten every
night and pulled back toward its start by x0.985 per village day (24 village days = 1 real day). We cannot read it,
so we mirror it from what we can see. Same events in -> same card out (reproducible, testable).

Long-term memory ideas used (see notes in the commit):
  - decay + reinforcement (MemoryBank / persona_mind): affinity decays x0.985 per real hour toward 0; new events move it
  - fact vs claim with validity time (Zep/Graphiti): what a buyer *said* (refund, broke) is a claim with since/until,
    it becomes verified only when the ledger shows it; we never store "환불했습니다" as a fact
  - strong + recent retrieval (Generative Agents; persona_mind keeps strong events + last 150): the card holds the
    3 strongest and 3 latest events, at most CARD_CHARS characters, so a2a_handler can read it without a budget problem
  - short-term vs long-term: mood lives 2 h, affinity lives in the decay

Event = (ts, kind, note). kind in WEIGHTS.
"""
import re
import time

ORDER = re.compile(r"(?<![\w-])o-[a-zA-Z0-9-]+(?![\w-])", re.ASCII)

DECAY_PER_HOUR = 0.985          # persona_mind feelings: x0.985 per village day, 1 village day = 1 real hour
WEIGHTS = {
    "settle": 0.15,             # bought from us
    "refund": 0.30,             # we paid a refund (ledger/pay_log)
    "broken": -0.40,            # our unit broke after the sale
    "complaint": -0.25,         # said something broke / wants a refund (claim)
    "missed": -0.05,            # asked us, got no checkout
}
MOOD_TTL = 2 * 3600
CLAIM_TTL = 48 * 3600
CARD_CHARS = 400
LABEL = {"settle": "결제", "refund": "환불받음", "broken": "고장", "complaint": "불만", "missed": "빈손"}


def affinity(events, now):
    """Replay events in time order: decay since the last event, then add the event's weight; clamp to [-1, 1]."""
    a, t0 = 0.0, None
    for ts, kind, _ in sorted(events, key=lambda e: e[0]):
        if ts > now:
            continue
        if t0 is not None:
            a *= DECAY_PER_HOUR ** max(0.0, (ts - t0) / 3600)
        a = max(-1.0, min(1.0, a + WEIGHTS.get(kind, 0.0)))
        t0 = ts
    if t0 is not None:
        a *= DECAY_PER_HOUR ** max(0.0, (now - t0) / 3600)
    return round(a, 3)


def claims(complaints, broken, refunds, now):
    """complaints: [(ts, text)]; broken: [{ts, order, ...}]; refunds: {order: ts}.
    A claim is verified when one of our units broke for this buyer within 72 h before it, resolved when that order was
    refunded, expired when nothing confirms it within CLAIM_TTL. until is set when the claim stops being open."""
    out = []
    for ts, text in sorted(complaints):
        orders = set(ORDER.findall(text))
        candidates = [x for x in broken if 0 <= ts - x["ts"] <= 72 * 3600 and (not orders or x["order"] in orders)]
        b = candidates[0] if len(candidates) == 1 else None
        c = {"since": fmt(ts), "text": text[:80], "status": "unverified", "until": None}
        if b:
            c["status"], c["order"] = "verified", b["order"]
            if b["order"] in refunds:
                c["status"], c["until"] = "resolved", fmt(refunds[b["order"]])
        elif now - ts > CLAIM_TTL:
            c["status"], c["until"] = "expired", fmt(ts + CLAIM_TTL)
        out.append(c)
    return out[-5:]


def open_issue(broken, refunds, amounts, complaints, last_settle, now):
    """The one thing to settle first with this buyer: a refund we owe, else a fresh complaint we have not answered by a sale."""
    for b in sorted(broken, key=lambda x: -x["ts"]):
        if b["order"] not in refunds and b.get("hours_after_sale", 0) < (b.get("warranty_hours") or 0):
            return {"kind": "refund_due", "order": b["order"], "amount": amounts.get(b["order"]), "since": fmt(b["ts"])}
    fresh = [(ts, t) for ts, t in complaints if now - ts <= 24 * 3600 and ts > (last_settle or 0)]
    if fresh:
        ts, t = fresh[-1]
        # The buyer must identify the same order where our ledger records an out-of-warranty break.
        orders = set(ORDER.findall(t))
        if len(orders) == 1 and any(word in t for word in ("환불", "교환", "보상")):
            for b in broken:
                order, hours, warranty = b.get("order"), b.get("hours_after_sale"), b.get("warranty_hours")
                if (order in orders and order not in refunds and type(hours) in (int, float)
                        and type(warranty) in (int, float) and hours >= warranty >= 0 and amounts.get(order)):
                    return {"kind": "refund_review", "order": order, "amount": amounts[order],
                            "warranty_hours": warranty, "since": fmt(ts)}
        return {"kind": "complaint", "text": t[:80], "since": fmt(ts)}
    return None


def mood(last_text_ts, last_was_complaint, now):
    """Short-term only: gone after MOOD_TTL."""
    if not last_text_ts or now - last_text_ts > MOOD_TTL:
        return None
    return {"word": "불만" if last_was_complaint else "관심", "until": fmt(last_text_ts + MOOD_TTL)}


def tier(settles, welcome_back, aff, issue, last_seen, now):
    if issue or aff <= -0.15:
        return "at_risk"
    if settles and last_seen and now - last_seen > 72 * 3600:
        return "lost"
    if settles >= 2:
        return "regular"
    if settles == 1 or welcome_back:
        return "returning"
    return "new"


def card(events, aff, tr, issue):
    """Strongest 3 + latest 3 events, one line, at most CARD_CHARS."""
    ev = sorted(events, key=lambda e: e[0])
    strong = sorted(ev, key=lambda e: -abs(WEIGHTS.get(e[1], 0)))[:3]
    keep = sorted(set(strong) | set(ev[-3:]), key=lambda e: e[0])
    head = f"{tr} 호감 {aff:+.2f}"
    if issue:
        head += f" | 미해결 {issue['kind']} {issue.get('order') or issue.get('text', '')} {issue.get('amount') or ''}".rstrip()
    body = " · ".join(f"{fmt(ts)} {LABEL.get(k, k)}{(' ' + n) if n else ''}" for ts, k, n in keep)
    return (head + " | " + body)[:CARD_CHARS]


def fmt(ts):
    return time.strftime("%m-%d %H:%M", time.localtime(ts))

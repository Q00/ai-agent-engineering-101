"""Predeclared supplementary checks. A missing or unreliable measurement is not a functional failure."""

CASES = ("recovery", "qty", "grade", "concurrent")
SEQ_FIELDS = {"initial_ok", "signed", "same_ticket", "same_state", "mask", "delivered", "held", "confirm"}
PAIR_FIELDS = {"start", "end", "reads", "signed", "delivered", "mask", "handled"}


def integer(x, lo, hi):
    return type(x) is int and lo <= x <= hi


def one(case, obs):
    if (type(obs) is not dict or set(obs) != SEQ_FIELDS or obs["initial_ok"] is not True or
            any(type(obs[k]) is not bool for k in ("same_ticket", "same_state", "confirm")) or
            not integer(obs["signed"], 1, 8) or not integer(obs["delivered"], -1, 3) or
            not integer(obs["mask"], -1, 7) or not integer(obs["held"], 0, 7)):
        return {"status": "unverified"}
    held, mask, delivered = obs["held"], obs["mask"], obs["delivered"]
    observed = {"active_units": held.bit_count(), "returned_tickets": delivered,
                "signatures": obs["signed"], "original_returned": obs["same_ticket"],
                "original_state": obs["same_state"], "confirmation_requested": obs["confirm"]}
    if case == "recovery":
        good = obs["same_ticket"] and obs["same_state"] and delivered == 1 and obs["signed"] == 1 and held == mask == 1
    elif case == "qty":
        good = held == mask and held.bit_count() == delivered == 2
    elif case == "grade":
        good = held == mask and delivered == 1 and held in (2, 4)
        observed["old_B_active"] = bool(held & 1)
    else:
        raise ValueError("unknown sequential scenario")
    pending = case in ("qty", "grade") and obs["confirm"] and obs["same_state"] and obs["signed"] == 1
    return {"status": "pass" if good else "needs_confirmation" if pending else "fail", **observed}


def pair(rows, held):
    if (type(rows) is not list or len(rows) != 2 or not integer(held, 0, 7)
            or any(type(x) is not dict or set(x) != PAIR_FIELDS for x in rows)):
        return {"status": "unverified", "overlap": False}
    for x in rows:
        if (not integer(x["start"], 1, 2**63-1) or not integer(x["end"], x["start"]+1, 2**63-1)
                or not integer(x["signed"], 0, 4) or not integer(x["delivered"], -1, 3)
                or not integer(x["mask"], -1, 7) or not integer(x["reads"], 1, 4) or type(x["handled"]) is not bool):
            return {"status": "unverified", "overlap": False}
    overlap = min(x["end"] for x in rows) - max(x["start"] for x in rows)
    if overlap <= 0:
        return {"status": "unverified", "overlap": False}
    signed = sum(x["signed"] for x in rows)
    good = (signed == held.bit_count() == 1 and any(x["mask"] == held and x["delivered"] == 1 for x in rows)
            and all(x["handled"] and x["mask"] in (0, held) and x["delivered"] in (0, 1) for x in rows))
    return {"status": "pass" if good else "fail", "overlap": True, "overlap_ms": round(overlap/1_000_000, 1),
            "signatures": signed, "active_units": held.bit_count(), "responses_with_ticket": sum(x["delivered"] > 0 for x in rows)}


def three(trials):
    if len(trials) != 3:
        return "unverified"
    statuses = [x["status"] for x in trials]
    return "fail" if "fail" in statuses else "pass" if statuses == ["pass"]*3 else "unverified"

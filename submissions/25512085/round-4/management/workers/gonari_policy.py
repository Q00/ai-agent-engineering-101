"""Policy for advisory delivery and recording. No execution or permission grants."""
OPTIONS = {
    "tool": {"improve", "observe", "unnecessary", "request_approval"},
    "protected": {"observe", "unnecessary", "request_approval"},
    "inventory": {"hold", "promote", "price_review", "observe"},
}
REASONS = {"repeated", "recovered", "insufficient", "permission", "low_impact",
           "holding_cost", "demand", "no_demand", "margin", "policy", "other"}
COOLDOWN = {"improve": 1800, "observe": 3600, "unnecessary": 21600, "request_approval": 21600,
            "hold": 7200, "promote": 3600, "price_review": 14400}
QUIET_SECONDS = 1800
QUIET_SUCCESSES = 5
REMIND_SECONDS = 21600


def scope(row):
    if row.get("kind") == "carrying":
        return "inventory"
    return "protected" if row["review"] else "tool"


def decision(row, value):
    if not isinstance(value, dict) or value.get("id") != row["id"]:
        return None
    choice, reason = value.get("choice"), value.get("reason")
    if (not isinstance(choice, str) or choice not in OPTIONS[scope(row)]
            or not isinstance(reason, str) or reason not in REASONS):
        return None
    return {"choice": choice, "reason": reason}


def interval(row, choice=None):
    period = COOLDOWN.get(choice, 1800)
    if row.get("quiet") or scope(row) == "protected":
        period = max(period, REMIND_SECONDS)
    return period

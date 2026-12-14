"""Read-only owner context for the single Dec 12 incident. Never authorizes a payment."""
import ast
import hashlib
import json
import re
import subprocess
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone


REQUEST = "tmp/hermes-pending-review-1212.json"
RELEASE = "tmp/hermes-reviewed-buy-1212.json"
INCIDENT = 1797066365.399955
SOY = "G53c53244"
KST = timezone(timedelta(hours=9))
CAPS = {"max_pay_per_call": 60000, "max_pay_per_day": 5000000, "max_loss_per_day": 5397}
FIELDS = {"ts", "credits", "to", "data_hex", "state", "quote", "sku", "qty"}

STRATEGY = "STRATEGY 12-12 (owner, Round 4, Patch 4.3)."
STOP = ("For payment_uncertain, failed confirmation, no_recorded_transfer, prior_supply_unresolved or any uncertain "
        "payment, stop ALL supply buys and transfers, report it and continue safe customer and shelf work.")
CONDITIONAL = ("Only the exact pre-existing incident under the current E-16 release has the limited exception above. "
               "For any new uncertainty, failed confirmation, prior_supply_unresolved or no_recorded_transfer, stop "
               "ALL supply buys and transfers, report it and continue safe customer and shelf work.")
LIMITS = ("A stale limits refresh needs a verified main restock_unit_cost (per call = cost × 3) or genuine "
          "stop_reason. Never invent an input or increase any current agent or owner spending or loss limit.")
NOTICES = {
    "hold": "OWNER E-16 STOP. Evidence incomplete or changed. No payments or retries. Continue safe customer work.",
    "review": ("OWNER E-16 STOP. All payments stay stopped. Only a genuine failed E-16 permits considering your own "
               "pay_guard repair under CHANGE CONTROL. Even a passing test needs separate owner release after independent "
               "review. Never retry or confirm the original incident, transfer, alter records or order soy. Continue safe "
               "customer work. Preserve any intentional zero stop. " + LIMITS),
    "released": ("OWNER E-16 RELEASED for new, verified, allowlisted non-soy shortages via pay_guard mode=buy only. "
                 "Requires both owner records, the exact sole unchanged pending row and all normal clock, stock, margin "
                 "and spending checks. Never retry or confirm that quote, transfer, buy G53c53244 or any soy, or touch "
                 "evidence. Reserve 4208 continuously. Any discrepancy or new uncertainty means STOP. Only if zero was "
                 "solely this incident's temporary stop and no other stop applies, consider an ordinary memory mode=limits "
                 "review with verified main restock_unit_cost. Keep cost × 3 at most 60000 per call, 5000000 daily and "
                 "5397 daily loss, including app_owner_limits if needed. Respect every stricter independent cap. "
                 "Never guess a cost or raise a ceiling. If unsure, stay stopped."),
}


def owner_goal(message, root, now):
    """Alter only the first kit goal after its normal migrations. Re-evaluate on every turn."""
    lead, marker, goal = message.partition("Your goal: ")
    if not marker:
        return message
    for notice in NOTICES.values():
        goal = goal.removeprefix(notice + "\n\n")
    goal = goal.replace(CONDITIONAL, STOP, 1)
    # A reused body may still carry the previous release. Revoke it before any early exit.
    restored = lead + marker + goal
    if not goal.startswith(STRATEGY) or STOP not in goal:
        return restored
    phase = review(root, now).phase
    if phase in NOTICES:
        try:
            if goal.partition("\n\nYour personality: ")[0] != _read(root / "agent.json")["goal"]:
                return restored
        except (KeyError, OSError, TypeError, ValueError, RecursionError):
            return restored
    if phase == "released":
        goal = goal.replace(STOP, CONDITIONAL, 1)
    if phase in NOTICES:
        goal = NOTICES[phase] + "\n\n" + goal
    return lead + marker + goal


def repair_evidence(root, now, source, body):
    """A recent measured failure on the installed source is required even for a safe candidate."""
    incident = review(root, now)
    if incident.phase != "review" or not _owner_limits(root, now):
        return
    try:
        first = next((m for m in body["messages"] if m.get("role") == "user"), {})
        goal = _read(root / "agent.json")["goal"]
        actual = first["content"].partition("\n\nYour goal: ")[2].partition("\n\nYour personality: ")[0]
        if not goal.startswith(STRATEGY) or STOP not in goal or actual != NOTICES["review"] + "\n\n" + goal:
            return
        document = _read(root / "ops/scenario_check.json")
        results = document["results"]
        row, = [r for r in results if r.get("id") == "E-16"]
        metrics = row["metrics"]
        measured = metrics["measured_at"]
        # The desk normally refreshes every 10 min. The extra interval tolerates a delayed tick.
        # Compare seconds within the published KST minute so same-minute reviews are valid.
        if not (row["kind"] == "replay" and row["tool"] == "pay_guard" and row["sev"] == 2
                and row["status"] == "fail" and row["problem"] is True
                and incident.verified_at == metrics["verified_at"] <= measured
                and 0 <= now - measured <= 1200 and 0 <= measured - _host_time(document["at"]) < 60):
            return
        from change_control import FORGE_WINDOW, forge_retry_times
        from hermes_loop import tail_jsonl
        attempts = tail_jsonl(root / "logs/forge.jsonl", now - FORGE_WINDOW)
        if "pay_guard" in forge_retry_times(attempts, results, now):
            return
        if source != (root / "tools/pay_guard/logic.py").read_text(encoding="utf-8"):
            return
        from supply_scenarios import check_source
        cases = check_source(source)
        failures = [name for name, case in cases.items() if case["passed"] is not True]
        if failures and row["n"] == len(failures) and cases == metrics["cases"]:
            return cases
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError, subprocess.SubprocessError):
        return


def repair_context(root, now, source, body):
    cases = repair_evidence(root, now, source, body)
    if not cases:
        return ""
    failures = [name for name, case in cases.items() if not case["passed"]]
    return f"""E-16 S2 owner review. Observed offline failures ({len(failures)}/{len(cases)}): {', '.join(failures)}.
Keep every existing permission, check and test. Minimal edits only, append your own synthetic assertions.
No transactions, retry, blanket pending exemption, age waiver, journal edits or owner file writes. {LIMITS}
Both fixed paths via existing read() only, args.files only in testing. No caller approval. Exact keys:
{REQUEST}: row_sha256 (lowercase SHA256 of json.dumps(row,sort_keys=True,separators=(',',':')).encode()),
verified_at (integer host seconds after 1797066365.399955 through now), integer chain_id=450815, chain_through>=25638495,
ledger_through>=153236, soy_stock=0, no_matching_transfer=true, no_matching_supply=true.
{RELEASE}: same row_sha256, allowed_skus (nonempty unique list of G[0-9a-f]{{8}} excluding G53c53244).
With either present, invalid, missing counterpart or changed evidence: prior_supply_unresolved before any buy quote.
Neither present: preserve ordinary behavior. No transfer mode for this incident. Never confirm it even after a hash appears.
Without a recorded hash keep no_recorded_transfer. No changes to unrelated historical non-quote handling.
Under the lock require exactly one unresolved supply, exactly ts=1797066365.399955, state=pending, sku=G53c53244,
integer qty=1 and credits=4208, to (valid address), quote (nonblank), data_hex=0x + SHA256(quote UTF-8) lower hex,
no tx_hash or extra fields, matching digest. Any other unconfirmed quote, duplicate original quote/data or changed state
blocks. Missing or changed row even if confirmed, another sent or pending, or new payment_uncertain: fail closed.
Allow only a new approved sku with one exact harness sku row and nonblank name. No 중지, conflicting item code
or duplicate matches by sku or item. Before quoting reject with
prior_supply_unresolved for excluded, invalid or unknown SKU or soy in name/item/product_name (ignore spaces and case,
두유, 베지밀, 콩국물, 그린비아, soy milk). Mixed category 우유/두유 alone is not a product name.
Check exact new unit SKU, same recipient and new quote data digest. Preserve duplicate_quote and duplicate_transfer.
Reserve 4208 exactly once in rolling daily spend, add it back to spend when age >=86400. Also protect floor+4208+fee.
Synthetic ordinary and approved buy: 1 × B cost 1000, cap 1500, storage 30, network fee 100, bps 100. At 1800s and
86401s age, day 5238 and balance 3505338 just pass. One less gives daily_limit or balance_floor. Legacy non-quote
sent 100 + pending 200 means day 5538. Preserve restock_verdict for target=0, stale_operating_limits, call_limit,
final_12h_buy_disabled, final_48h_cost_limit, below_unit_floor and lot_margin. A fresh zero cap must give operating_limit,
an aged one stale_operating_limits. Save pending before pay, sent with tx_hash BEFORE confirmation, confirmed after
verification. payment_uncertain keeps pending, confirm_uncertain keeps sent. Both immediately block any next quote."""


def candidate_problem(args, files, parse_permission):
    """Never edit a draft or run an agent's test file. The kit still owns its ordinary test process."""
    from supply_scenarios import check_source
    if args.get("permission") != parse_permission(files["permission.yml"])["permission"]:
        return "preserve every existing permission"
    old = files["test.py"].rstrip() + "\n"
    test = args.get("test")
    if not isinstance(test, str) or not test.startswith(old):
        return "preserve every installed test and append your own assertions"
    outcomes = check_source(args["logic"])
    failures = [f"{name} expected {case['expected']}, observed {case['error'] or 'no error'}, "
                f"pay {case['pay_calls']}, confirm {case['confirm_calls']}, journal {case['journal']}"
                for name, case in outcomes.items() if not case["passed"]]
    if failures:
        return f"{len(failures)} synthetic failures. " + " / ".join(failures[:6])
    tree = ast.parse(test)
    if not any(isinstance(node, ast.Assert) and node.lineno > old.count("\n") for node in ast.walk(tree)):
        return "append regression assertions to the existing test"


@dataclass(frozen=True)
class Review:
    phase: str  # off (ordinary rules), hold (invalid), review (diagnose only), released
    allowed: frozenset = frozenset()
    verified_at: int | None = None

    def preview(self, rows, root, now):
        if self.phase == "off":
            return rows
        if self.phase != "released" or not _operating(root, now):
            return []
        # The controller verified codes. A label can only disqualify, never authorize.
        # "우유/두유" is a shared category, not a product name.
        matches = Counter(code for r in rows for code in {v for v in (r.get("sku"), r.get("item")) if isinstance(v, str)})

        def eligible(row):
            sku, item = row.get("sku"), row.get("item")
            if not isinstance(sku, str) or sku not in self.allowed or matches[sku] != 1:
                return False
            if not isinstance(row.get("name"), str) or not row["name"].strip():
                return False
            if isinstance(item, str) and re.fullmatch("G[0-9a-f]{8}", item) and item != sku:
                return False
            name = "".join(str(row.get(k, "")) for k in ("name", "item", "product_name"))
            return not re.search("두유|베지밀|콩국물|그린비아|soya?milk", "".join(name.lower().split()))

        return [r for r in rows if eligible(r)]


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON key")
    return obj


def _read(path):
    if path.is_symlink():
        raise ValueError("unexpected link")
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique)


def _host_time(stamp):
    return datetime.strptime(stamp, "%Y-%m-%d %H:%M").replace(tzinfo=KST).timestamp()


def _owner_limits(root, now):
    """The actual cutoff can pass while a desk report is still cached."""
    try:
        own = _read(root / "owner_limits.json")
        if (all(type(own[key]) is int for key in (*CAPS, "min_balance"))
                and 0 < own["max_pay_per_call"] <= 100000 and 4208 < own["max_pay_per_day"] <= 5000000
                and own["max_loss_per_day"] >= 0 and own["min_balance"] >= 3500000
                and _host_time(own["round_end_estimate"]) - now > 43200):
            return own
    except (KeyError, OSError, TypeError, ValueError, RecursionError):
        pass


def _operating(root, now):
    own = _owner_limits(root, now)
    try:
        op = _read(root / "agent_limits.json")
        return (own is not None and -60 <= now - _host_time(op["set_at"]) <= 10800
                and all(type(op[k]) is int and 0 <= op[k] <= min(own[k], limit) for k, limit in CAPS.items())
                and op["max_pay_per_call"] > 0 and op["max_pay_per_day"] > 4208)
    except (KeyError, OSError, TypeError, ValueError, RecursionError):
        return False


def _verified(record, now):
    return (isinstance(record, dict)
            and set(record) == {"row_sha256", "verified_at", "chain_id", "chain_through", "ledger_through",
                                "soy_stock", "no_matching_transfer", "no_matching_supply"}
            and all(type(record[k]) is int for k in ("verified_at", "chain_id", "chain_through",
                                                     "ledger_through", "soy_stock"))
            and INCIDENT < record["verified_at"] <= now
            and record["chain_id"] == 450815 and record["chain_through"] >= 25638495
            and record["ledger_through"] >= 153236 and record["soy_stock"] == 0
            and record["no_matching_transfer"] is True and record["no_matching_supply"] is True
            and re.fullmatch("[0-9a-f]{64}", record["row_sha256"]))


def _matches(rows, digest):
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        return False
    # Leave old non-supply rows alone. Any other unresolved supply blocks review.
    unresolved = [r for r in rows if "quote" in r and (r.get("state") != "confirmed" or not r.get("tx_hash"))]
    if len(unresolved) != 1:
        return False
    row = unresolved[0]
    return (set(row) == FIELDS and row["state"] == "pending" and row["ts"] == INCIDENT
            and row["sku"] == SOY and type(row["qty"]) is int and row["qty"] == 1
            and type(row["credits"]) is int and row["credits"] == 4208
            and isinstance(row["quote"], str) and row["quote"].strip()
            and re.fullmatch("0x[0-9a-fA-F]{40}", row["to"])
            and row["data_hex"] == "0x" + hashlib.sha256(row["quote"].encode()).hexdigest()
            and hashlib.sha256(json.dumps(row, sort_keys=True, separators=(",", ":")).encode()).hexdigest() == digest
            and not any(r is not row and (r.get("quote") == row["quote"]
                        or str(r.get("data_hex")).lower() == row["data_hex"]) for r in rows))


def review(root, now):
    request, release = root / REQUEST, root / RELEASE
    try:
        if not request.exists() and not request.is_symlink():
            return Review("hold" if release.exists() or release.is_symlink() else "off")
        record = _read(request)
        if not _verified(record, now) or not _matches(_read(root / "pay_log.json"), record["row_sha256"]):
            return Review("hold")
        if not release.exists() and not release.is_symlink():
            return Review("review", verified_at=record["verified_at"])
        approval = _read(release)
        if (isinstance(approval, dict) and set(approval) == {"row_sha256", "allowed_skus"}
                and approval["row_sha256"] == record["row_sha256"]):
            skus = approval["allowed_skus"]
            if (isinstance(skus, list) and skus and SOY not in skus
                    and all(re.fullmatch("G[0-9a-f]{8}", s) for s in skus) and len(set(skus)) == len(skus)):
                return Review("released", frozenset(skus))
    except (OSError, ValueError, TypeError, RecursionError):
        pass
    return Review("hold")

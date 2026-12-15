"""The decision record and its scoring.

Decision records keep the model's expectations and checks for deployment safeguards.
The decision history evaluates deployed changes on matched 24-hour outcome windows.
Pure functions; cycle.py does the file work. Nothing here deploys or decides anything.
"""

import json
import math
import os
import re
import time

import competitor
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

import fcntl
import limits

METRICS = {
    "rank": "rank on the board at the last layer 1 tick (lower is better)",
    "cash": "book cash at the last layer 1 tick",
    "cash_plus_stock": "book cash + stock at cost at the last layer 1 tick",
    "cash_sales_24h": "0.75 × public-ledger net cash flow + 0.25 × revenue over 24 h",
    "share_3h_pct": "our share of market sales in the 3 h ledger window, in percent",
    "sales_3h": "our sales in the 3 h ledger window (count)",
    "revenue_3h": "our revenue in the 3 h ledger window",
    "buys_3h": "what we spent on supply in the 3 h ledger window",
    "signed_rate_pct": "signed checkouts / customer inquiries in the 3 h window, in percent",
    "tool_fail_rate_pct": "fails / calls of one tool in the 3 h window, in percent (needs `tool`)",
    "sku_sales_3h": "our sales of one SKU in the 3 h ledger window (needs `sku`)",
}
OPS = {
    ">=": lambda a, b: a >= b,
    "<=": lambda a, b: a <= b,
    ">": lambda a, b: a > b,
    "<": lambda a, b: a < b,
}
MIN_CHECK_H = 6  # a check earlier than this is one cycle of noise
MAX_CHECK_H = 48
DAY = 24 * 3600
OWNER_KINDS = ("money", "irreversible", "blocked")
RIGHT, WRONG, OVERLAP, UNKNOWN = "맞음", "틀림", "겹침", "판단 불가"
NO_CHANGE = "no_change"
VERDICTS = (RIGHT, WRONG, OVERLAP, UNKNOWN)
DECISION_METHOD = "deploy_24h"
ADJACENT_METHOD = "deploy_adjacent"


@contextmanager
def deploy_lock(meta):
    """Serialize deploy, watchdog, and verdict writers without blocking readers of the JSON."""
    with open(Path(meta) / ".deploy.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def write_deploys(meta, deploys):
    path = Path(meta) / "deploys.json"
    scratch = path.with_suffix(".json.tmp")
    scratch.write_text(json.dumps(deploys, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    scratch.replace(path)


def valid_deploy_check(check):
    return (
        isinstance(check, dict)
        and check.get("metric") in METRICS
        and check.get("op") in OPS
        and _num(check.get("value"))
        and _when(check.get("at")) is not None
    )


def deploy_started_at(dep):
    return dep.get("restarted_at") or dep.get("ts") or 0


def stacked_eval_hours(deploys, started, hours):
    """The newest watchdog entry also covers the remaining watch time of releases it contains."""
    return max([hours] + [
        (deploy_started_at(dep) - started) / 3600 + (dep.get("eval_h") or 2)
        for dep in deploys if dep.get("status") == "watch"
    ])


def record_concurrent_deploys(deploys):
    newest = deploys[-1]
    at = deploy_started_at(newest)

    def summary(dep):
        return {"version": dep["version"], "ts": deploy_started_at(dep), **limits.eval_scope(dep)}

    for dep in deploys[:-1]:
        experiment = (dep.get("owner_approval") or {}).get("experiment") or {}
        hours = experiment.get("hours")
        start = deploy_started_at(dep)
        if (_num(hours) and start <= at < start + hours * 3600
                and dep.get("status") in ("watch", "kept")):
            overlap = {"start": at, "end": start + hours * 3600, "reason": "overlapping release and experiment"}
            newest.setdefault("experiment_window_overlap", []).append(dict(overlap, version=dep["version"]))
            dep.setdefault("experiment_window_overlap", []).append(dict(overlap, version=newest["version"]))
        check_at = _when((dep.get("check") or {}).get("at")) or 0
        if dep.get("status") == "watch" or (dep.get("status") == "kept" and check_at > at):
            newest.setdefault("concurrent_deploys", []).append(summary(dep))
            dep.setdefault("concurrent_deploys", []).append(summary(newest))


def book_problem(sample, since=None):
    book_ts = sample.get("book_ts")
    now = sample["ts"]
    if not _num(book_ts) or book_ts > now:
        return "book update missing or invalid"
    if now - book_ts > 1800:
        return "book update older than 30 minutes"
    if since is not None and book_ts < since:
        return "book has not updated since restart"
    return None


def deploy_measurement_problem(dep, sample, check, deployments=()):
    since = deploy_started_at(dep)
    if dep.get("status") == "rolled_back":
        return "deployment is no longer active"
    peers = [peer for peer in dep.get("concurrent_deploys", []) if peer["ts"] <= sample["ts"]]
    if sample.get("active_version") != dep["version"]:
        later = [d for d in deployments if since < deploy_started_at(d) <= sample["ts"]]
        if not any(d["version"] == sample.get("active_version") for d in later) or not dep.get("scope"):
            return "deployment is no longer active"
        peers.extend(limits.eval_scope(d) for d in later)
    if peers:
        for kind, target in (("tools", check.get("tool")), ("skus", check.get("sku"))):
            if target and target in limits.eval_scope(dep)[kind] and all(
                peer[kind] and target not in peer[kind] and (kind != "skus" or not peer.get("all_skus"))
                for peer in peers
            ):
                break
        else:
            return "overlapping deployments cannot be separated for this metric"
    issue = book_problem(sample, since)
    if issue:
        return issue
    key = "window_from" if check["metric"] not in ("cash", "cash_plus_stock", "rank") else "snapshot_ts"
    if check["metric"] == "cash_sales_24h":
        key = "economics_from"
    start = sample.get(key)
    if not _num(start) or start < since:
        return "measurement includes time before the deployment"
    return None


def fill_deploy_verdicts(deploys, samples):
    """Store the first available aggregate at or after each check's timestamp, once."""
    samples = sorted(samples, key=lambda sample: sample["ts"])
    changed = False
    for dep in deploys:
        check = dep.get("check")
        if "verdict" in dep or not valid_deploy_check(check):
            continue
        at = _when(check["at"])
        for sample in samples:
            if sample["ts"] < max(at, deploy_started_at(dep)):
                continue
            strict = dep.get("watch_rules", 1) >= 3
            issue = deploy_measurement_problem(dep, sample, check, deploys) if strict else None
            if issue:
                pending = {"reason": issue, "observed_at": sample["ts"]}
                if dep.get("verdict_pending") != pending:
                    dep["verdict_pending"] = pending
                    changed = True
                continue
            actual = value(sample, check["metric"], check.get("tool"), check.get("sku"))
            if _num(actual):
                dep["verdict"] = {"value": actual, "pass": OPS[check["op"]](actual, check["value"]),
                                  "judged_at": sample["ts"]}
                dep.pop("verdict_pending", None)
                changed = True
                break
    return changed


def restore_deploy_checks(deploys, history):
    """Recover checks and their first cycle measurement from already-scored labpc decisions."""
    changed = False
    for row in sorted(history, key=lambda row: row.get("scored_at") or 0):
        check = row.get("check")
        if row.get("source") != "labpc" or row.get("action") not in ("deploy_queue", "deploy_new") or not valid_deploy_check(check):
            continue
        if row.get("verdict") not in (RIGHT, WRONG):
            continue
        for dep in deploys:
            if (dep.get("watch_rules", 1) >= 3 or dep.get("version") != row.get("version") or dep.get("by") != "meta-agent"
                    or not 0 <= dep["ts"] - (row.get("decision_ts") or 0) <= 900):
                continue
            if "check" not in dep:
                dep["check"] = check
                changed = True
            scored = row.get("scored_at") or 0
            if ("verdict" not in dep and dep["check"] == check and _num(row.get("actual"))
                    and scored >= _when(check["at"])):
                actual = row["actual"]
                dep["verdict"] = {"value": actual, "pass": OPS[check["op"]](actual, check["value"]),
                                  "judged_at": scored}
                changed = True
    return changed


def metrics(m, sc):
    """What this cycle measured, in the units of METRICS. Missing numbers are None."""
    m, sc = m or {}, sc or {}
    last = (m.get("watchdog") or {}).get("last") or {}
    win = sc.get("window") or {}
    cu = m.get("customers") or {}
    economics = m.get("economics") or {}
    own = economics.get("own") or {}
    num = lambda x: (
        x if isinstance(x, (int, float)) and not isinstance(x, bool) else None
    )
    cash, stock = num(last.get("cash")), num(last.get("stock_cost"))
    asks, signed = num(cu.get("asks_window")), num(cu.get("signed_window"))
    tools = {}
    for k, x in (m.get("tools") or {}).items():
        if isinstance(x, dict) and num(x.get("calls")):
            tools[k] = round(100 * (x.get("fails") or 0) / x["calls"], 2)
    skus = None
    if isinstance(win.get("sku"), list):
        skus = {
            x.get("sku"): x.get("ours") or 0 for x in win["sku"] if isinstance(x, dict)
        }
    return {
        "rank": num(last.get("rank")),
        "cash": cash,
        "cash_plus_stock": None if cash is None or stock is None else cash + stock,
        "cash_sales_24h": num(own.get("score")) if not own.get("unpriced") else None,
        "economics_from": num(economics.get("start")),
        "decision_windows": sc.get("decision_windows") or {},
        "adjacent_windows": sc.get("adjacent_windows") or [],
        "share_3h_pct": None
        if num(win.get("share")) is None
        else round(100 * win["share"], 2),
        "sales_3h": num(win.get("our_sales")),
        "revenue_3h": num(win.get("our_revenue", win.get("our_revenue_unsealed"))),
        "buys_3h": num((win.get("our_buys") or {}).get("total")),
        "signed_rate_pct": round(100 * signed / asks, 1)
        if asks and signed is not None
        else None,
        "tools": tools,
        "skus": skus,
        "tick_ts": num(last.get("ts")),
        "book_ts": num(last.get("book_ts")),
        "active_version": last.get("active_version"),
        "snapshot_ts": num(last.get("ts")),
        "window_from": min(win.get("from", 0), (m.get("ts") or 0) - 3600 * (m.get("hours") or 3))
                       if win else None,
    }


def value(mx, metric, tool=None, sku=None):
    if metric == "tool_fail_rate_pct":
        return (mx.get("tools") or {}).get(tool)
    if metric == "sku_sales_3h":
        return None if mx.get("skus") is None or not sku else mx["skus"].get(sku)
    return mx.get(metric) if metric in METRICS else None


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _target(x, gaps, name):
    """metric, tool, sku of an `expected` or `check` object."""
    metric = x.get("metric")
    if metric not in METRICS:
        gaps.append(f"{name}.metric {metric!r} is not one the program can measure")
    if metric == "tool_fail_rate_pct" and not x.get("tool"):
        gaps.append(f"{name} names no tool")
    if metric == "sku_sales_3h" and not x.get("sku"):
        gaps.append(f"{name} names no sku")
    return {
        "metric": metric,
        "tool": x.get("tool") or None,
        "sku": x.get("sku") or None,
    }


def record_gap(raw, table, gaps):
    raw = raw if isinstance(raw, dict) else {}
    leader = table.get("leader", {})
    cash = {key: leader.get(key) for key in ("cash_gap", "visible_cash_gap")}
    for key, expected in cash.items():
        observed = raw.get(key)
        if (key not in raw or (observed is not None if expected is None else
                              not _num(observed) or abs(observed - expected) > 1)):
            gaps.append(f"gap.{key} differs from the measured 24 h gap")
    items = [{"sku": row["sku"], "grade": row["grade"]} for row in competitor.priorities(table)]
    reported = raw.get("items")
    if reported != items and (not items or reported != items[:1]):
        gaps.append("gap.items must begin with the top measured product and grade")
    response = str(raw.get("response") or "").strip()[:400]
    if not response:
        gaps.append("gap.response needs this cycle's experiment or next candidate")
    return dict(cash, items=items, response=response)


def record(p, mx, now, *, competition=None):
    """The four parts of the decision record out of the model's answer `p`, cleaned, plus what is missing.

    Returns (record, gaps). The program adds the baseline (the check metric as measured now) and the check time.
    A check earlier than MIN_CHECK_H is moved to MIN_CHECK_H and named as a gap."""
    p = p if isinstance(p, dict) else {}
    gaps = []
    alts = [
        {"option": str(a.get("option"))[:300], "why_not": str(a.get("why_not"))[:300]}
        for a in (
            p.get("alternatives") if isinstance(p.get("alternatives"), list) else []
        )
        if isinstance(a, dict)
        and str(a.get("option") or "").strip()
        and str(a.get("why_not") or "").strip()
    ]
    if len(alts) < 2:
        gaps.append(f"{len(alts)} alternatives with a reason, 2 are required")
    e = p.get("expected") if isinstance(p.get("expected"), dict) else None
    exp = None
    if e is None:
        gaps.append("no expected effect")
    else:
        exp = _target(e, gaps, "expected")
        exp.update(
            {
                "from": e.get("from"),
                "to": e.get("to"),
                "within_hours": e.get("within_hours"),
                "text": str(e.get("text") or "")[:300],
            }
        )
        if not (_num(e.get("from")) and _num(e.get("to"))):
            gaps.append("expected effect has no numbers (from, to)")
        if not (_num(e.get("within_hours")) and e["within_hours"] > 0):
            gaps.append("expected effect has no time (within_hours)")
    c = p.get("check") if isinstance(p.get("check"), dict) else None
    chk = None
    if c is None:
        gaps.append("no check criterion")
    else:
        chk = _target(c, gaps, "check")
        hours = c.get("after_hours")
        if not _num(hours):
            gaps.append("check has no time (after_hours)")
            hours = MIN_CHECK_H
        elif hours < MIN_CHECK_H:
            gaps.append(
                f"adjusted: check after {hours:g} h is earlier than {MIN_CHECK_H} h; moved to {MIN_CHECK_H} h"
            )
        hours = min(max(float(hours), MIN_CHECK_H), MAX_CHECK_H)
        if c.get("op") not in OPS:
            gaps.append(f"check.op {c.get('op')!r} is not one of {sorted(OPS)}")
        if not _num(c.get("value")):
            gaps.append("check has no number (value)")
        base = value(mx or {}, chk["metric"], chk["tool"], chk["sku"])
        if base is None and chk["metric"] in METRICS:
            gaps.append(
                f"check metric {chk['metric']} cannot be measured in this cycle"
            )
        chk.update(
            {
                "op": c.get("op"),
                "value": c.get("value"),
                "after_hours": hours,
                "text": str(c.get("text") or "")[:300],
                "baseline": base,
                "at": int(now + hours * 3600),
            }
        )
    conf = p.get("confidence")
    if not (_num(conf) and 0 <= conf <= 1):
        gaps.append("confidence is not a number from 0 to 1")
        conf = None
    gap_record = {}
    if competition is not None:
        gap_record["gap"] = record_gap(p.get("gap"), competition, gaps)
        for label, target in (("expected", exp), ("check", chk)):
            if target and target["metric"] in ("share_3h_pct", "sales_3h", "revenue_3h", "buys_3h", "sku_sales_3h"):
                gaps.append(f"{label}.metric uses a 3 h outcome; evaluate strategy over 24 h")
            time_key = "within_hours" if label == "expected" else "after_hours"
            if target and target["metric"] != "tool_fail_rate_pct" and _num(target[time_key]) and target[time_key] < 24:
                gaps.append(f"{label} needs at least 24 h for a strategy outcome")
    return {
        **gap_record,
        "alternatives": alts,
        "expected": exp,
        "check": chk,
        "confidence": conf,
    }, gaps


def split_owner(items):
    """needs_owner holds only what the owner must decide: money that moves (a transfer, a refund approval), something
    that cannot be undone, or a move that a limit or a missing permission blocks. Returns (kept, moved): `moved`
    items become the loop's own tasks."""
    kept, moved = [], []
    for x in items if isinstance(items, list) else []:
        if (
            isinstance(x, dict)
            and x.get("kind") in OWNER_KINDS
            and str(x.get("item") or "").strip()
            and str(x.get("basis") or "").strip()
        ):
            kept.append(
                {
                    "item": str(x["item"])[:400],
                    "kind": x["kind"],
                    "basis": str(x["basis"])[:300],
                }
            )
        else:
            t = x.get("item") if isinstance(x, dict) else x
            if str(t or "").strip():
                moved.append(str(t)[:400])
    return kept, moved


def unanswered(flags, p):
    """Flags ("F1: ...") that the answer names neither in its reason nor in next_candidates or own_tasks."""
    p = p if isinstance(p, dict) else {}
    said = json.dumps([p.get("reason"), p.get("next_candidates"), p.get("own_tasks")], ensure_ascii=False)
    return [x for x in flags if not re.search(r"(?<![A-Za-z0-9])" + re.escape(x.split(":")[0]) + r"(?![0-9])", said)]


def own_tasks(items, moved=()):
    out = []
    for x in items if isinstance(items, list) else []:
        if isinstance(x, dict) and str(x.get("task") or "").strip():
            out.append(
                {
                    "task": str(x["task"])[:400],
                    "when": "done" if x.get("when") == "done" else "next_cycle",
                    "result": str(x.get("result") or "")[:400],
                }
            )
    for t in moved:
        out.append(
            {
                "task": t,
                "when": "next_cycle",
                "result": "",
                "moved_by_code": "not money, not irreversible, not blocked by a limit or permission",
            }
        )
    return out


# ---------------------------------------------------------------- scoring


def decision_deploy(d, deploys):
    """Match an actual restart to its originating decision, never a blocked proposal."""
    if d.get("action") not in ("deploy_queue", "deploy_new", "deploy", "policy_change"):
        return None
    if d.get("deferred"):
        return next((dep for dep in deploys
                     if dep.get("version") == d.get("version") and dep.get("meta_run") == d.get("run")
                     and dep.get("status") in ("watch", "kept", "rolled_back")), None)
    if d.get("deployed") is False:
        return None
    matches = [dep for dep in deploys if dep.get("version") == d.get("version")
               and abs((dep.get("ts") or 0) - d["ts"]) <= 900]
    return min(matches, key=lambda dep: abs(dep["ts"] - d["ts"]), default=None)


def product_outcome(pair, skus):
    """Summarize the same scoped products in each window, with full sale and cost coverage."""
    results = []
    for window in pair:
        products = window.get("products") or {}
        rows = [products.get(sku) for sku in skus]
        if any(row is None or not _num(row.get("cash_per_h")) or row["matched"] != row["own_sales"]
               or (row["own_sales"] and not _num(row.get("margin"))) for row in rows):
            return None
        sales = sum(row["own_sales"] for row in rows)
        demand = sum(row["demand"] for row in rows)
        if not demand:
            return None
        share = sales / demand
        results.append({
            "sales": sales, "share": share, "se": math.sqrt(share * (1 - share) / demand),
            "margin": sum(row.get("margin") or 0 for row in rows),
            "cash_per_h": sum(row["cash_per_h"] for row in rows),
        })
    return results


def score(d, now, mx, deploys):
    """Record a no-change count or a completed deployment's 24 h assessment."""
    dep = decision_deploy(d, deploys)
    dec = d.get("decision") or {}
    out = {
        "method": DECISION_METHOD,
        "scored_at": int(now),
        "source": d.get("source", "labpc"),
        "id": d.get("id") or str(d["ts"]),
        "decision_ts": d["ts"],
        "decision_kst": time.strftime("%Y-%m-%d %H:%M", time.localtime(d["ts"])),
        "run": d.get("run"),
        "action": d.get("action"),
        "version": d.get("version"),
        "confidence": dec.get("confidence"),
    }
    if dec.get("gap"):
        out["gap"] = dec["gap"]
    if d.get("action") == "none" and not d.get("queue_only") and not d.get("policy_change"):
        return dict(out, verdict=NO_CHANGE, basis="변경 없음")
    if not dep:
        return None
    start = deploy_started_at(dep)
    end = start + DAY
    if now < end:
        return None
    out.update(deployed_at=start, window_end=end)
    if dep.get("status") == "rolled_back" and (dep.get("rolled_back_at") or start) < end:
        return dict(out, verdict=UNKNOWN, basis="24시간 창이 끝나기 전에 롤백됨")
    pair = (mx.get("decision_windows") or {}).get(str(start))
    peers = [other for other in deploys if other is not dep and other.get("status") != "aborted"
             and (start <= deploy_started_at(other) < end or start <= (other.get("rolled_back_at") or 0) < end)]
    if peers:
        overlap = ", ".join(sorted({other["version"] for other in peers}))
        skus = set((dep.get("scope") or {}).get("decision_skus") or [])
        # A release or rollback within the baseline can also change the measured products.
        baseline = [other for other in deploys if other is not dep and other.get("status") != "aborted"
                    and (start - DAY <= deploy_started_at(other) < start
                         or start - DAY <= (other.get("rolled_back_at") or 0) < start)]
        if not skus or any(
            (scope := (other.get("scope") or {}).get("decision_skus")) is None or skus.intersection(scope)
            for other in peers + baseline
        ):
            return dict(out, verdict=OVERLAP, basis="24시간 창에 다른 배포 또는 롤백: " + overlap)
        products = product_outcome(pair, sorted(skus)) if pair else None
        if not products:
            return dict(out, verdict=UNKNOWN, basis="겹치는 배포와 품목은 다르지만 전후 품목 수지 자료가 부족함")
        before, after = products
        cash = after["cash_per_h"] - before["cash_per_h"]
        margin = after["margin"] - before["margin"]
        share = after["share"] - before["share"]
        se = math.hypot(before["se"], after["se"])
        verdict = UNKNOWN
        if cash > 0 and margin >= 0 and share >= -2 * se:
            verdict = RIGHT
        elif cash < 0 and margin <= 0 and share <= 2 * se:
            verdict = WRONG
        basis = (f"품목 {', '.join(sorted(skus))} 판매 {before['sales']}→{after['sales']}, "
                 f"마진 {margin:+,.0f}, 현금/시간 {cash:+,.0f}, 점유율 {100 * share:+.2f}pp ± {100 * se:.2f}pp SE")
        return dict(out, verdict=verdict, basis=basis, decision_skus=sorted(skus), before=before, after=after,
                    margin_change=margin, cash_per_h_change=cash, share_change=share, share_change_se=se)
    if not pair:
        return dict(out, verdict=UNKNOWN, basis="배포 전후 24시간 장부 범위 없음")
    before, after = pair
    out.update(before=before, after=after)
    if any(not _num(w.get(k)) for w in pair for k in ("cash_sales_24h", "share", "se")):
        return dict(out, verdict=UNKNOWN, basis="현금+매출 또는 판매 점유율 측정값 없음")
    cash = after["cash_sales_24h"] - before["cash_sales_24h"]
    share = after["share"] - before["share"]
    se = math.hypot(before["se"], after["se"])
    # Require agreement across outcomes. An uncertain share change cannot negate a cash change.
    basis = f"현금+매출 변화 {cash:+,.0f}; 판매 점유율 변화 {100 * share:+.2f}pp ± {100 * se:.2f}pp SE"
    verdict = UNKNOWN
    if cash > 0 and share >= -2 * se:
        verdict = RIGHT
    elif cash < 0 and share <= 2 * se:
        verdict = WRONG
    return dict(out, verdict=verdict, basis=basis, cash_sales_change=cash, share_change=share, share_change_se=se)


# ---------------------------------------------------------------- the other harness's decisions

BLOCK = re.compile(r"```decision\s*\n(.*?)\n```", re.S)


def _when(x, fallback=None):
    if _num(x):
        return int(x)
    for fmt in ("%Y-%m-%d %H:%M", "%Y%m%d-%H%M"):
        try:
            return int(
                time.mktime(time.strptime(str(x)[: len(time.strftime(fmt))], fmt))
            )
        except (ValueError, TypeError):
            pass
    return fallback


def peer_decisions(folder, source="orca"):
    """Decisions of the other harness from its diagnosis files (*.md) in `folder`.

    A file carries its decision as a fenced block that starts with ```decision and holds one JSON object:
    decided_at ("YYYY-MM-DD HH:MM" KST or epoch seconds), action, version, alternatives, expected, check,
    confidence, and, in check, the baseline it measured. A file without the block still gives one entry (no
    criterion), so the comparison shows it."""
    out = []
    for f in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if not f.endswith(".md"):
            continue
        try:
            body = open(f"{folder}/{f}", errors="replace").read()
        except OSError:
            continue
        ts0 = _when(f[:13])
        blocks = BLOCK.findall(body)
        if not blocks:
            if ts0:
                out.append(
                    {
                        "source": source,
                        "id": f,
                        "ts": ts0,
                        "run": f,
                        "action": None,
                        "version": None,
                        "decision": {},
                        "no_block": True,
                    }
                )
            continue
        for i, b in enumerate(blocks):
            try:
                p = json.loads(b)
            except ValueError:
                p = None
            if not isinstance(p, dict):
                if not ts0:
                    continue
                out.append(
                    {
                        "source": source,
                        "id": f"{f}#{i}",
                        "ts": ts0 or 0,
                        "run": f,
                        "action": None,
                        "version": None,
                        "decision": {},
                        "no_block": True,
                    }
                )
                continue
            ts = _when(p.get("decided_at"), ts0)
            if not ts:
                continue
            rec, gaps = record(p, {}, ts)
            base = (
                (p.get("check") or {}).get("baseline")
                if isinstance(p.get("check"), dict)
                else None
            )
            if rec["check"]:
                rec["check"]["baseline"] = base if _num(base) else None
            out.append(
                {
                    "source": source,
                    "id": f if len(blocks) == 1 else f"{f}#{i}",
                    "ts": ts,
                    "run": f,
                    "action": p.get("action"),
                    "version": p.get("version"),
                    "deployed": bool(p.get("deployed")),
                    "decision": rec,
                    "record_gaps": [
                        g for g in gaps if "cannot be measured in this cycle" not in g
                    ],
                }
            )
    return out


def adjacent_scores(scored, now, windows):
    """Keep one descriptive outcome per release and completed interval."""
    seen = {str(row["id"]) for row in scored if row.get("method") == ADJACENT_METHOD}
    output = []
    for window in windows:
        before, after = window["before"], window["after"]
        ident = f'{window["version"]}:{after["start"]}:{after["end"]}'
        if ident in seen:
            continue

        def per_hour(key):
            return (round(after[key] * 3600 / after["seconds"] - before[key] * 3600 / before["seconds"], 2)
                    if _num(before.get(key)) and _num(after.get(key)) else None)

        def amount(value):
            return f"{value:+,.0f}" if value is not None else "미확인"

        basis = (f'{window["previous"]} {before["seconds"]/3600:.2f}h → '
                 f'{window["version"]} {after["seconds"]/3600:.2f}h · '
                 f'판매 {before["sales"]}→{after["sales"]}건 · 매입 {before["buy_units"]}→{after["buy_units"]}개 · '
                 f'{"공개" if before.get("cash_source") == "public" else "장부"} 현금 '
                 f'{amount(before["cash_change"])}→{amount(after["cash_change"])}')
        output.append(dict(window, method=ADJACENT_METHOD, id=ident, source="labpc", scored_at=int(now),
                           deployed_at=after["start"], window_end=after["end"], basis=basis, verdict=OVERLAP,
                           per_hour_change={key: per_hour(key) for key in ("sales", "buy_units", "buy_total", "cash_change")}))
        seen.add(ident)
    return output


def run(decisions, peers, scored, now, mx, deploys):
    """Score only actual changes once, and tally no-change decisions separately."""
    seen = {(s.get("source", "labpc"), str(s.get("id")))
            for s in scored if s.get("method") == DECISION_METHOD}
    new, waiting = adjacent_scores(scored, now, mx.get("adjacent_windows", ())), []
    for d in [*decisions, *peers]:
        key = (d.get("source", "labpc"), str(d.get("id") or d.get("ts")))
        if not d.get("ts") or key in seen:
            continue
        dep = decision_deploy(d, deploys)
        if dep and deploy_started_at(dep) + DAY > now:
            waiting.append({
                "source": key[0],
                "decision_kst": time.strftime("%Y-%m-%d %H:%M", time.localtime(d["ts"])),
                "action": d["action"],
                "version": dep["version"],
                "check": {"at": deploy_started_at(dep) + DAY},
            })
            continue
        row = score(d, now, mx, deploys)
        if row:
            new.append(row)
            seen.add(key)
    return new, waiting



def decision_history(scored):
    """Distribution over the retained history and up to eight examples per source."""
    sources = {}
    for row in scored:
        if row.get("method") == DECISION_METHOD:
            src = row.get("source", "labpc")
            sources.setdefault(src, []).append(row)
    counters = {src: Counter(row.get("verdict") for row in records)
                for src, records in sources.items()}
    recent = [row for records in sources.values()
              for row in [x for x in records if x.get("verdict") in VERDICTS][-8:]]
    adjacent = [row for row in scored if row.get("method") == ADJACENT_METHOD][-6:]
    return counters, sorted([*recent, *adjacent], key=lambda row: row.get("scored_at") or 0)

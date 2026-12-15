"""Read-only R4 observability. No models, market calls, signing or ledger writes."""
from __future__ import annotations

from collections import Counter, defaultdict
from contextlib import contextmanager
from hashlib import sha256
import importlib.util
import json
import math
from pathlib import Path
import re
import sqlite3
import sys
import time
import unicodedata
from dialogue_privacy import text as dialogue_text
from referral_dashboard import service_conversations,service_ledger,conversation_summary


def event_id(ref):
    return sha256(b"r4:customer-demand:event:v1\0" + ref.encode()).hexdigest()


def normalize(value):
    return re.sub(r"[^a-z0-9가-힣]", "", unicodedata.normalize("NFKC", str(value)).casefold())


def safe_text(value, limit=180):
    text = str(value or "")[:limit]
    text = re.sub(r"0x[a-fA-F0-9]{32,}|(?:sk-|ghp_)[A-Za-z0-9_-]{15,}|eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", "[비공개]", text)
    return re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[비공개]", text)


def load_json(path):
    return json.loads(path.read_text())


@contextmanager
def readonly(path):
    # mode=ro also prevents silently creating a new, empty DB at a wrong path.
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        yield db
    finally:
        db.rollback()
        db.close()



FAILURE_STAGES = {"not_started", "prepare", "model", "decision_validation", "authority", "execute", "complete"}
TIMEOUT_TYPES = {"TimeoutError", "TimeoutExpired", "ReadTimeout", "ConnectTimeout", "WriteTimeout", "PoolTimeout"}
ERROR_TYPES = TIMEOUT_TYPES | {
    "JSONDecodeError", "ValueError", "TypeError", "KeyError", "RuntimeError",
    "HTTPError", "HTTPStatusError", "CalledProcessError", "OSError",
    "ConnectionError", "ConnectError", "RemoteProtocolError", "BrokenPipeError",
}


def failure_details(rows):
    # The trace records exception classes and stages. Publish only recognized
    # values, independently of messages, customer input, or provider responses.
    for row in reversed(rows):
        payload = row.get("payload", {})
        role = row.get("role")
        if role != "model_error" and not (role == "tool" and payload.get("validation") == "tool_unavailable"):
            continue
        stage, error = payload.get("failure_stage"), payload.get("error_type")
        if not isinstance(stage, str) or stage not in FAILURE_STAGES:
            stage = "model" if role == "model_error" else None
        error = error if isinstance(error, str) and error in ERROR_TYPES else None
        if stage == "model":
            if error in TIMEOUT_TYPES:
                return "model_timeout", stage, error
            if error == "JSONDecodeError":
                return "model_invalid_response", stage, error
            return "model_failed", stage, error
        if stage == "decision_validation":
            return "model_invalid_response", stage, error
        if stage in {"execute", "complete"}:
            return "native_tool_failed", stage, error
        if stage == "prepare":
            return "inventory_prepare_failed", stage, error
        if stage == "authority":
            return "decision_authority_failed", stage, error
        return "response_error", stage, error
    return "response_error", None, None


def classify(rows):
    tools = [r.get("payload", {}) for r in rows if r.get("role") == "tool"]
    labels = {p.get("validation") for p in tools if isinstance(p.get("validation"), str)}
    channels = {p.get("customer_channel") for p in tools if isinstance(p.get("customer_channel"), str)}
    counts = [p["selected_count"] for p in tools if type(p.get("selected_count")) is int]
    selected = counts[-1] if counts else None
    information = [p for p in tools if p.get("action") == "conditional_inventory_information"]
    inventory_status = information[-1].get("inventory_status") if information else None
    if information and type(information[-1].get("info_count")) is int:
        selected = information[-1]["info_count"]
    complete = any(p.get("coverage", {}).get("complete") is True for p in tools if isinstance(p.get("coverage"), dict))
    ends = [r for r in rows if r.get("role") == "customer_received"]
    final = max(ends, key=lambda r: r.get("at", 0)) if ends else None
    data = final.get("payload", {}).get("data", {}) if final else {}
    data = data if isinstance(data, dict) else {}
    checkout = "signed_checkout" in labels | channels or "checkout_jwt" in data
    intents = [r.get("payload", {}).get("product_inquiry") for r in rows
               if r.get("role") == "model" and r.get("payload", {}).get("action") == "conditional_product_selection"]
    if checkout:
        cause = "checkout"
    elif intents and intents[-1] is False:
        cause = "plain_text"
    elif "tool_unavailable" in labels:
        cause = "response_error"
    elif final and final.get("payload", {}).get("state") in {"failed", "canceled"}:
        cause = "response_error"
    elif inventory_status == "not_owned":
        cause = "exact_not_owned"
    elif inventory_status == "owned_unavailable":
        cause = "owned_unavailable"
    elif selected is not None and selected > 0:
        cause = "offered"
    elif labels & {"conditional_checkout_hold", "verified_checkout_hold", "checkout_hold_unverified", "manufacturer_expiry_unverified"} and inventory_status != "no_candidate":
        cause = "conditions_held"
    elif selected == 0 and complete:
        cause = "no_candidate"
    elif selected is not None and selected > 0:
        cause = "offered"
    elif "public_verification_unavailable" in labels:
        cause = "lookup_unverified"
    elif any(r.get("role") == "model_error" for r in rows):
        cause = "response_error"
    elif not final:
        cause = "in_progress"
    elif "public_text_only" in labels:
        cause = "plain_text"
    else:
        cause = "unclassified"
    starts = [r["at"] for r in rows if r.get("role") == "customer" and isinstance(r.get("at"), (int, float))]
    seconds = max(0, final["at"] - min(starts)) if starts and final else None
    outcome, stage, error = failure_details(rows) if cause == "response_error" else (cause, None, None)
    inventory_match = {
        "not_owned": "exact_not_owned",
        "owned_unavailable": "owned_unavailable",
        "available": "offer_verified",
    }.get(inventory_status if isinstance(inventory_status, str) else None, "unknown")
    if cause == "no_candidate":
        inventory_match = "no_candidate"
    elif cause == "offered":
        inventory_match = "offer_verified"
    return {"cause": cause, "outcome": outcome, "failure_stage": stage, "error_type": error,
            "inventory_match": inventory_match, "selected_count": selected, "coverage_complete": complete,
            "inventory_status": inventory_status,
            "checkout": checkout, "replied": bool(final), "latency_seconds": round(seconds, 2) if seconds is not None else None,
            "validations": sorted(labels)[:12]}


def lexical_candidates(term, offers):
    """Only literal normalized name matches. Never a claim of condition fit."""
    key = normalize(term)
    if len(key) < 2:
        return []
    seen, result = set(), []
    for row in offers:
        sku = row.get("sku")
        if sku in seen or key not in normalize(row.get("name", "")):
            continue
        seen.add(sku)
        result.append({k: row.get(k) for k in ("sku", "name", "grade", "price_credits")})
    return result[:5]


def in_window(at, start, end):
    return isinstance(at, (int, float)) and start <= at < end


def is_probe(ref, known, excluded):
    return ref in known or event_id(ref) in excluded


def aggregate(requests, sales, start, end):
    rows = [r for r in requests if in_window(r["at"], start, end)]
    settled = [r for r in sales if r["status"] in {"settled", "refunded"} and in_window(r.get("settled"), start, end)]
    issued = [r for r in sales if in_window(r["created"], start, end)]
    latencies = sorted(r["latency_seconds"] for r in rows if r["latency_seconds"] is not None)
    return {"requests": len(rows), "replied": sum(r["replied"] for r in rows),
            "offered": sum(r["selected_count"] is not None and r["selected_count"] > 0 for r in rows),
            "checkout_requests": sum(r["checkout"] for r in rows), "checkout_rows": len(issued),
            "settled": len(settled), "refunded": sum(r["status"] == "refunded" for r in settled),
            "ledger_margin": sum(r["price"] - r["cost"] for r in settled if r["status"] == "settled"),
            "actual_profit": None, "causes": dict(Counter(r["cause"] for r in rows)),
            "outcomes": dict(Counter(r.get("outcome", r["cause"]) for r in rows)),
            "p50_seconds": latencies[len(latencies) // 2] if latencies else None,
            "p95_seconds": latencies[max(0, math.ceil(len(latencies) * .95) - 1)] if latencies else None,
            "start": start, "end": end}


class Collector:
    def __init__(self, operator):
        self.op = Path(operator).resolve()
        self.prod = self.op.parent / "round-4"
        helper = self.op / "evidence/20261126-buyer-conversion/measure_conversion_readonly.py"
        sys.path.insert(0, str(helper.parent))
        spec = importlib.util.spec_from_file_location("r4_dashboard_trace_reader", helper)
        self.trace = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.trace)

    def collect(self, now=None):
        now = now or time.time()
        errors, freshness = [], []

        def attempt(name, fn, fallback):
            try:
                result = fn()
                freshness.append({"source": name, "ok": True})
                return result
            except (OSError, ValueError, KeyError, sqlite3.Error, TypeError):
                errors.append(name)
                freshness.append({"source": name, "ok": False})
                return fallback

        def demand_read():
            with readonly(self.prod / "state/r4-demand/customer-demand.sqlite3") as db:
                events = {r["event_ref"]: dict(r) for r in db.execute("SELECT * FROM events WHERE observed_at>=?", (now - 7 * 86400,))}
                excluded = {r[0] for r in db.execute("SELECT event_ref FROM exclusions")}
                options, constraints = defaultdict(list), defaultdict(list)
                for r in db.execute("SELECT o.* FROM options o JOIN events e USING(event_ref) WHERE e.observed_at>=? ORDER BY group_no,item_no", (now - 7 * 86400,)):
                    options[r["event_ref"]].append({"term": safe_text(r["canonical"]), "group": r["group_no"]})
                for r in db.execute("SELECT c.* FROM constraints c JOIN events e USING(event_ref) WHERE e.observed_at>=? ORDER BY constraint_no", (now - 7 * 86400,)):
                    constraints[r["event_ref"]].append({"kind": r["kind"], "value": safe_text(r["value"]) or "기록값 없음"})
                return events, excluded, options, constraints

        events, excluded, options, constraints = attempt("수요 DB", demand_read, ({}, set(), {}, {}))
        context = attempt("공개 재고", lambda: load_json(self.op / "runtime/native-customer-context/latest.json"), {})
        offers = [r for r in context.get("units", []) if r.get("state") == "available"]
        for row in offers:
            row["name"] = safe_text(row.get("name"))
        summary = attempt("수요 집계", lambda: load_json(self.prod / "host_inputs/customer-demand-summary.json"), {})

        def ledger_read():
            with readonly(self.prod / "state/r4-benefits/benefits.sqlite3") as db:
                sales = [dict(r) for r in db.execute("SELECT sku,price,cost,created,status,settled FROM sale")]
                intents = [dict(r) for r in db.execute("SELECT plan_id,sku,qty,total,state,created FROM stock_intent WHERE created>=? ORDER BY created DESC LIMIT 500", (now - 7 * 86400,))]
                plans = [dict(r) for r in db.execute("SELECT id,planned,status,choices FROM stock_plan WHERE planned>=? ORDER BY planned DESC LIMIT 300", (now - 7 * 86400,))]
                recovery = None
                tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('recovery_grant','recovery_use')")}
                if tables == {"recovery_grant", "recovery_use"}:
                    recovery = [dict(r) for r in db.execute("""SELECT g.request_ref,g.issued_at,g.expires_at,u.amount,s.status,s.settled
                        FROM recovery_grant g LEFT JOIN recovery_use u ON u.grant_ref=g.request_ref
                        LEFT JOIN sale s ON s.id=u.sale_id
                        WHERE g.expires_at>? OR s.status IN ('issued','cancel_requested','paid','missing') OR s.settled>=?""",
                        (now - 7 * 86400, now - 7 * 86400))]
                return sales, intents, plans, recovery

        sales, intents, plans, recovery = attempt("매매·매입 장부", ledger_read, ([], [], [], None))
        latest_plan = plans[0] if plans else None
        plan_terms = defaultdict(list)
        plan_finance = None
        for plan in plans:
            try:
                choices = json.loads(plan["choices"])
                if plan is latest_plan:
                    plan_finance = {k: v for k, v in choices.get("finance", {}).items() if k in {"cash", "cash_reserve", "holding_and_dues", "spend_room", "pending_cost", "stock_cost", "benefits_buffer", "refund_buffer"}}
                for choice in choices.get("lexical_choices", []):
                    for term in choice.get("requested_terms", []):
                        linked = [i for i in intents if i["plan_id"] == plan["id"] and i["sku"] == choice.get("sku")]
                        plan_terms[normalize(term)].append({"at": plan["planned"], "sku": choice.get("sku"), "plan_state": plan["status"],
                                                           "intents": [{k: i[k] for k in ("state", "qty", "total", "created")} for i in linked]})
            except (ValueError, TypeError, AttributeError):
                if "매입 계획 해석" not in errors:
                    errors.append("매입 계획 해석")

        data = attempt("실제 문의 추적", lambda: self.trace.read_data(self.op), ([], {}, {}, set(), {}))
        _, groups, customers, known, meta = data
        recovery_by_ref = {r["request_ref"]: r for r in recovery or []}
        requests, probes = [], []
        conversations = {}
        for ref, customer in customers.items():
            at = customer.get("at", 0)
            if at < now - 7 * 86400 or at > now:
                continue
            eid = event_id(ref)
            if is_probe(ref, known, excluded):
                probes.append(at)
                continue
            trace_rows=groups.get(ref, [])
            messages=[]
            for row in trace_rows:
                payload=row.get('payload',{})
                if row.get('role')=='customer':messages.append({'role':'request','at':row.get('at'),'text':dialogue_text(payload.get('text','')),'data':None})
                elif row.get('role')=='customer_received':messages.append({'role':'reply','at':row.get('at'),'text':dialogue_text(payload.get('reply','')),'data':None})
            conversations[eid[:16]]={'id':eid[:16],'at':at,'messages':messages,'reply_available':any(m['role']=='reply' for m in messages),
                                     'probe':False,'source':'customer_trace','coverage_note':'해당 문의의 실제 요청·응답 원문입니다. 금융 권리·서명·연락처는 가렸습니다.'}
            facts = classify(trace_rows)
            event = events.get(eid)
            items = options.get(eid, [])
            conditions = constraints.get(eid, [])
            related = []
            for item in items:
                candidates = lexical_candidates(item["term"], offers)
                procurement = [p for p in plan_terms.get(normalize(item["term"]), []) if p["at"] >= at][:4]
                related.append({**item, "current_candidates": candidates, "procurement_candidates": procurement})
            grant_ref = sha256(b"r4:service-recovery:grant:v1\0" + ref.encode()).hexdigest()
            grant = recovery_by_ref.get(grant_ref)
            benefit = {k: grant[k] for k in ("issued_at", "expires_at", "amount", "status", "settled")} if grant else None
            linked = bool(grant and grant["amount"] is not None and grant["status"] in {"settled", "refunded"} and grant["settled"] is not None)
            requests.append({"id": eid[:16], "at": at, "items": related, "constraints": conditions,
                             "recorded_outcome": event["outcome"] if event else None,
                             "demand_recorded": bool(event), "trial_eligible": bool(event and event["outcome"] == "no_match" and not conditions),
                             "settlement_link": "recovery_code_settled" if linked else "unlinked", "recovery": benefit, "conversation_available":bool(messages), **facts})
        requests.sort(key=lambda r: r["at"], reverse=True)
        service_dialogues,dialogue_coverage,clocks=attempt('소개 대화',lambda:service_conversations(self.op,now,readonly),({}, {'available':False},{}))
        referrals=attempt('소개 장부',lambda:service_ledger(self.prod,now,readonly,clocks),{'status':'unavailable','metrics':None,'partners':[],'rows':[],'note':'소개 장부를 읽지 못했습니다. 0건을 뜻하지 않습니다.'})
        referrals.update(conversations=sorted([conversation_summary(r) for r in service_dialogues.values()],key=lambda r:r['at'],reverse=True),conversation_coverage=dialogue_coverage,advertising='on_hold')
        return {"observed_at": now, "referrals":referrals,"_conversations":{"customer":conversations,"referral":service_dialogues}, "requests": requests, "probes": probes, "sales": sales, "recovery": recovery,
                "offers": [{k: r.get(k) for k in ("sku", "name", "grade", "price_credits", "category_path", "expires_at")} for r in offers],
                "inventory_at": context.get("observed_at"), "inventory_until": context.get("valid_until"),
                "demand_at": summary.get("observed_at"), "demand_until": summary.get("valid_until"),
                "finance": plan_finance, "finance_at": latest_plan["planned"] if latest_plan else None,
                "intents": [{k: r[k] for k in ("sku", "qty", "total", "state", "created")} for r in intents],
                "source_status": freshness, "errors": errors,
                "trace_invalid_lines": sum(x.get("invalid_lines", 0) for rows in meta.values() if isinstance(rows, list) for x in rows if isinstance(x, dict))}


def project(snapshot, hours):
    now = snapshot["observed_at"]
    length = hours * 3600
    current = aggregate(snapshot["requests"], snapshot["sales"], now - length, now)
    previous = aggregate(snapshot["requests"], snapshot["sales"], now - 2 * length, now - length)
    rows = [r for r in snapshot["requests"] if in_window(r["at"], now - length, now)]
    demand = defaultdict(lambda: {"events": set(), "eligible_events": set(), "candidates": []})
    for row in rows:
        for item in row["items"]:
            d = demand[item["term"]]
            d["events"].add(row["id"])
            if row["trial_eligible"]:
                d["eligible_events"].add(row["id"])
            d["candidates"] = item["current_candidates"]
    products = [{"term": term, "requests": len(d["events"]), "trial_eligible": len(d["eligible_events"]), "candidate_skus": len(d["candidates"])} for term, d in demand.items()]
    products.sort(key=lambda r: (-r["requests"], r["term"]))
    bins = min(hours, 24)
    series = []
    for i in range(bins):
        start = now - length + i * length / bins
        a = aggregate(snapshot["requests"], snapshot["sales"], start, start + length / bins)
        series.append({k: a[k] for k in ("start", "end", "requests", "offered", "settled")})
    bad = set(snapshot["errors"])
    recovery = snapshot.get("recovery")
    recovery_metrics = None if recovery is None else {
        "issued": sum(in_window(r["issued_at"], now - length, now) for r in recovery),
        "available": sum(r["amount"] is None and r["expires_at"] > now for r in recovery),
        "held": sum(r["amount"] is not None and r["status"] in {"issued", "cancel_requested", "paid", "missing"} for r in recovery),
        "redeemed": sum(r["amount"] is not None and r["status"] in {"settled", "refunded"} and in_window(r["settled"], now - length, now) for r in recovery),
        "credits": sum(r["amount"] for r in recovery if r["amount"] is not None and r["status"] in {"settled", "refunded"} and in_window(r["settled"], now - length, now)),
    }
    if "실제 문의 추적" in bad:
        for win in (current, previous):
            for key in ("requests", "replied", "offered", "checkout_requests", "p50_seconds", "p95_seconds", "causes", "outcomes"):
                win[key] = None
        series = []
    if "매매·매입 장부" in bad:
        for win in (current, previous):
            for key in ("checkout_rows", "settled", "refunded", "ledger_margin"):
                win[key] = None
    return {"schema": "r4-dashboard.v1", "shop": "outseop-r4", "hours": hours,
            "observed_at": now, "current": current, "previous": previous, "requests": rows,
            "series": series, "demand": products[:30], "excluded_probes": sum(in_window(t, now - length, now) for t in snapshot["probes"]),
            "service_recovery": recovery_metrics, "referrals":snapshot.get("referrals"),
            "coverage": {"parsed": sum(r["demand_recorded"] for r in rows), "total": len(rows),
                         "pending_parse": sum(not r["demand_recorded"] for r in rows),
                         "request_settlement_links": sum(r["settlement_link"] == "recovery_code_settled" for r in rows),
                         "trace_invalid_lines": snapshot["trace_invalid_lines"]},
            **{k: snapshot[k] for k in ("offers", "inventory_at", "inventory_until", "demand_at", "demand_until", "finance", "finance_at", "intents", "source_status", "errors")}}

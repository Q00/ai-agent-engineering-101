"""Bounded tool observations and high-carry inventory advice. No trading operations."""
import hashlib
import json
import re

from gonari_policy import QUIET_SECONDS, QUIET_SUCCESSES, decision, interval
from harness_outcomes import classify, FAILURES
from harness_diagnostics import log_error

DAY = 86400
SAMPLE = 30
SALES_PATCH = "515c1b005176096640c32a7ee9c6d363cdb1d85d2be8303f17fbf87353bb6490"


def read(path, default=None):
    try:
        return json.loads(path.read_bytes())
    except (OSError, ValueError):
        return default


def stock_options(project, now):
    """Use only current authenticated stock and the owner's existing clearance constraints."""
    summary = read(project / "app/store-presence/owner-summary.json", {})
    cat = read(project / "app/market-control/shop_catalog.json", {})
    plan = summary.get("plan") or {}
    if (not summary.get("stock_current") or not plan.get("active")
            or cat.get("source") != "authenticated_inventory"
            or not 0 <= now - cat.get("generated_at", 0) <= 90
            or not 0 <= now - summary.get("generated_at", 0) <= 240
            or not 0 <= now - plan.get("generated_at", 0) <= 240):
        return []
    live = {x["sku"]: x for x in cat["rows"] if x.get("kind") == "goods" and x.get("grade") == "C"
            and x.get("available_quantity", 0) > 0}
    options = []
    for r in plan.get("clearance", []):
        sku = r.get("sku", "")
        if not re.fullmatch("G[a-fA-F0-9]{8}", sku) or sku not in live:
            continue
        item = live[sku]
        if (any(type(r.get(k)) is not int or r[k] < 0 for k in
                ("hourly","price","wait_h","sold","quotes","market_sales","review_price"))
                or not 0 < r["review_price"] <= r["price"] == item.get("sell_price")
                or not 0 < r["wait_h"] <= 24 or not r["hourly"]):
            continue
        qty = item["available_quantity"]
        carry = r["hourly"] * qty
        if carry * 10 < summary.get("carry", 0):
            continue
        # Product names remain on the operator board. Only IDs and numeric evidence go to the model.
        ident = hashlib.sha256(f"{sku}/C/{r['price']}/{qty}/{carry}".encode()).hexdigest()[:16]
        options.append(dict(id="STK-"+ident, kind="carrying", tool="inventory", version=1,
                            review=True, sku=sku, qty=qty, price=r["price"], hourly=carry,
                            wait=r["wait_h"], cost=carry*r["wait_h"], sold=r["sold"],
                            quotes=r["quotes"], trades=r["market_sales"], reference=r["review_price"],
                            label=str(item["name"])[:45], expires=min(cat["generated_at"]+90,
                            plan["generated_at"]+240, summary["generated_at"]+240)))
    return sorted(options, key=lambda x:-x["hourly"])[:2]


def samples(records, targets):
    out = {k:[] for k in targets}
    for event in records:
        name = event.get("action")
        if isinstance(name, str) and name in out:
            kind = classify(event,name).kind
            if kind in FAILURES or kind == "success":
                out[name].append((event["ts"], kind == "success"))
    return out


def latest_checks(events, registry, now):
    """Unqueued test failures lack a content ID. Report only the tool, never infer a request."""
    checks = {}
    for event in events:
        if event.get("action") != "forge_tool" or not now-DAY <= event["ts"] <= now:
            continue
        try:
            result = json.loads(event["observation"])
        except (ValueError, KeyError, TypeError, RecursionError):
            continue
        if not isinstance(result,dict):
            continue
        name = result.get("tool")
        if not isinstance(name,str) or name not in registry or not re.fullmatch("[a-z][a-z0-9_]{1,40}",name):
            continue
        if event["ts"] < registry[name].get("activated_at",0):
            continue
        if result.get("test") == "passed":
            checks.pop(name, None)
        if result.get("test") != "failed" or result.get("request_id") or result.get("queued"):
            continue
        error = str(result.get("error",""))
        kind = ("mock_inventory" if error.startswith("PermissionError: this agent runs without its shop entity")
                else "lint" if error.startswith("lint_") else "unverified")
        checks[name] = dict(ts=event["ts"],kind=kind)
    return checks


def summary(points):
    n = len(points)
    ok = sum(int(v) for _,v in points)
    return dict(n=n, ok=ok, failed=n-ok, pct=round(ok*100/n,1) if n else None)


def measurements(points, at, now, start):
    # Show measured samples only. Never substitute a 100% rate for missing observations.
    before = summary([x for x in points if max(start, at-DAY) <= x[0] < at][-SAMPLE:])
    after = summary([x for x in points if at <= x[0] <= min(now, at+DAY)][:SAMPLE])
    delta = round(after["pct"]-before["pct"],1) if min(before["n"],after["n"]) >= 5 else None
    return dict(before=before, after=after, delta=delta)


def snapshot_metric(project, cut, now, records):
    # The outer sales call may succeed even if its nested snapshot write failed.
    path = project / "logs/sales_inventory_snapshot.log"
    errors = []
    with path.open("rb") as f:
        f.seek(max(0,f.seek(0,2)-524288))
        for line in f:
            item = log_error(line.decode("utf8","replace").strip())
            if item and "PermissionError" in item[1]:
                errors.append(item[0])
    issues = [e["ts"] for e in records(project / "logs/checkout_audit.jsonl", 2<<20)
              if cut-DAY <= e["ts"] <= now-3]
    # One logged error must not count against several checkouts.
    points = []
    for ts in issues:
        nearest = min((v for v in errors if (v < cut)==(ts < cut) and abs(ts-v)<=2),
                      key=lambda v:abs(ts-v), default=None)
        points.append((ts, nearest is None))
        if nearest is not None:
            errors.remove(nearest)
    doc = read(project / "app/market-control/sales_inventory_snapshot.json", {})
    stamp = doc.get("observed_at",0)
    return dict(**measurements(points,cut,now,0), saved=stamp if cut <= stamp <= now else None,
                recurred=any(not v and ts>=cut for ts,v in points) or any(v >= cut for v in errors))


def condition(row, previous, points, now):
    last = row.get("last_error", 0)
    if not last:
        return {}
    success = 0
    for ts,ok in reversed(points):
        if ts <= last or not ok:
            break
        success += 1
    quiet = now-last >= QUIET_SECONDS and success >= QUIET_SUCCESSES
    epoch = previous.get("epoch", 0)
    if last > previous.get("last_error",last) and previous.get("quiet"):
        epoch = last
    return dict(quiet=quiet, clean=success, last_error=last, epoch=epoch)


def compare(project, registry, history, outcomes, prior, points, records, now):
    """Follow an observed switch of active bundle, including manually approved releases."""
    effects = []
    tracked = dict(prior.get("tracked", {}))
    for name in set(points):
        entry = registry.get(name, {})
        bundle = entry.get("bundle_sha")
        if not bundle or not entry.get("activated_at"):
            continue
        old = tracked.get(name, {})
        version = entry["version"]
        if old.get("hash") != bundle:
            cut = entry["activated_at"]
            prior_version = old.get("version")
            if name == "sales_handler" and bundle == SALES_PATCH:
                prior_version = 90
            tags = {r["id"] for r in outcomes if r["tool"] == name and r["status"] == "active"}
            keys = [k for k,v in history.items() if v["tool"]==name and v["version"]==prior_version
                    and v["first"] <= cut and cut-v["last"] <= DAY]
            if tags:
                keys = sorted(tags)
            old = dict(hash=bundle, version=version, at=cut, prev=prior_version, ids=keys[:8],
                       start=old.get("at",0))
            tracked[name] = old
        if not old.get("prev") or not 0 <= now-old["at"] <= 7*DAY:
            continue
        if not old["ids"] and bundle != SALES_PATCH:
            continue
        effect = dict(tool=name, version=version, previous=old["prev"], at=old["at"], ids=old["ids"],
                      **measurements(points[name],old["at"],now,old["start"]))
        if name=="sales_handler" and bundle==SALES_PATCH:
            try:
                effect["snapshot"] = snapshot_metric(project,old["at"],now,records)
            except (ValueError, TypeError, OSError):
                effect["snapshot_unknown"] = True
        effects.append(effect)
    return tracked, sorted(effects, key=lambda e:-e["at"])[:8]


def enrich(root, rows, history, results, path, now, records):
    from tool_versions import atomic
    project = root / "project"
    state = root / "tool-forge/gonari-review.json"
    old = read(state,{})
    registry = read(project/"logs/tool_registry.json",{})["active"]
    names = {v["tool"] for v in history.values() if v["tool"] in registry}
    names.update(x for x in old.get("tracked",{}) if x in registry)
    if "sales_handler" in registry:
        names.add("sales_handler")
    log = project / "logs/react.jsonl"
    points = samples(records(log, 8<<20), names)
    checks = latest_checks(records(log, 2<<20), registry, now)
    tracked, effects = compare(project, registry, history, results, old, points, records, now)
    signals = {k:v for k,v in old.get("signals",{}).items() if k in history}
    events = {}
    for e in records(path):
        if isinstance(e.get("id"),str) and e["id"] in history:
            events.setdefault(e["id"], []).append(e)
    for row in rows:
        key = row["id"]
        if not row["review"]:
            check = checks.get(row["tool"])
            row["goal"] += " · 격리 시험에는 실매장 인증·통신 없이 모의 입력과 회귀 검사 사용"
            if check:
                row["precheck"] = check
                if check["kind"] == "mock_inventory":
                    row["goal"] += " · 이 도구의 이전 시험에서 매장 인증을 요구해 중단됨. 모의 재고로 정상·누락 사례 검증. 인증·권한 추가 금지"
        prior = signals.get(key,{})
        monitor = condition(row, prior, points.get(row["tool"],[]), now)
        if monitor:
            signals[key] = monitor
            row.update(monitor)
        start = max(history[key]["first"],row.get("epoch",0))
        valid = [x for x in events.get(key,[]) if start <= x["ts"] <= now and x.get("review") is row["review"]
                 and x.get("version")==row["version"] and x.get("tool")==row["tool"]]
        picked = [(e["ts"],decision(row,e)) for e in valid if e.get("protocol")==2 and e.get("choice")]
        latest = next(((ts,v) for ts,v in reversed(picked) if v),None)
        if latest:
            row["decision"] = dict(latest[1],ts=latest[0])
        if row.get("epoch"):
            row["delivered"] = valid[-1]["ts"] if valid else None
        # Unanswered advice remains pending. Older delivery-only receipts must not be
        # mistaken for a manager decision after the policy upgrade.
        sent = next((e["ts"] for e in reversed(valid) if e.get("protocol")==2),0)
        row["next_at"] = sent + interval(row,latest[1]["choice"] if latest else None) if sent else 0
    atomic(state, json.dumps(dict(tracked=tracked,signals=signals),allow_nan=False).encode())
    return effects

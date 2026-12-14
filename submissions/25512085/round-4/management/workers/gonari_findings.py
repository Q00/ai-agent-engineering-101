"""Turn verified tool revisions into bounded, non-executable manager advisories."""
import hashlib
import json
from pathlib import Path
import re

PROTECTED = {"sales_handler", "supply_batch", "supply_stock", "refund_verified", "sync_policy"}
KINDS = {
    "permission": ("쓰기 권한 불일치", "저장 경로와 선언을 대조하고 권한 확대 없이 재현"),
    "suppressed": ("저장·전송 오류 누락 위험", "실패가 호출자에게 전달되는지 검증"),
    "shared": ("여러 도구의 동시 쓰기", "동시 저장 시 유실 여부 확인"),
    "repeated": ("반복 실행 오류", "동일 조건을 모의 재현하고 회귀 검사"),
    "error": ("구문 오류", "문법 교정 후 회귀 검사"),
    "size": ("도구 복잡도 경고", "중복 분기 축소 및 기존 동작 보존"),
    "runtime": ("실행 실패 비율 증가", "정책 보류를 제외한 실제 실패 재현"),
    "uncertain": ("송금 결과 미확정", "원장 대조 전 재시도 금지"),
    "anomaly": ("응대 이상", "고객 원문 없이 모의 사례 검토"),
}
LABELS = {"재고 스냅샷 저장 권한 불일치", "결제서 감사 기록 저장 누락 위험", "예약 정보 저장 누락 위험"}


def revision(project, name, registry):
    from tool_versions import read_version
    from forge_runner import parse_permission
    from direct_forge_policy import routing
    active = registry.get(name, {})
    try:
        snap = read_version(project / "tools", name)
        if snap.bundle_sha != active.get("bundle_sha") or snap.version != active.get("version"):
            return None
        perm = parse_permission(snap.files[0].decode("utf-8-sig")).get("permission") or {}
        safe = (name not in PROTECTED and not any(perm.get(k) for k in
                ("wallet", "pay", "pay_limit", "handles", "exec", "write"))
                and all(i == "shop" for i in perm.get("identity", []))
                and routing(project, name, perm) == "direct")
        return snap.version, snap.bundle_sha, safe
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def cases(project, lint, now):
    registry = json.loads((project / "logs/tool_registry.json").read_bytes())
    if not 0 <= now - registry["checked_at"] <= 180:
        raise ValueError("stale registry")
    cache, rows = {}, []

    def add(label, kind, key, detail, group="", title=""):
        name, _, tag = label.partition("@")
        if not re.fullmatch("[a-z][a-z0-9_]{1,40}", name):
            return
        if name not in cache:
            cache[name] = revision(project, name, registry["active"])
        current = cache[name]
        if not current or (tag and tag != "v" + str(current[0])):
            return
        version, bundle, safe = current
        digest = hashlib.sha256(f"{name}/{bundle}/{kind}/{key}".encode()).hexdigest()[:16]
        headline, goal = KINDS[kind]
        rows.append(dict(id="GON-" + digest, tool=name, version=version, group=group, kind=kind,
                         reason=title if title in LABELS else headline, evidence=detail, goal=goal,
                         review=not safe or kind == "uncertain"))

    # Never copy arbitrary messages, exception strings, source text or customer data.
    diag = lint["diagnostics"]
    members = {i["id"]: i for i in diag["findings"] if i["severity"] in ("warning", "high")}
    for group in diag["groups"]:
        items = [members[k] for k in group["members"] if k in members]
        if not items or any(i.get("unverified") for i in items):
            continue
        primary = items[0]
        if primary["kind"] not in KINDS:
            continue
        locations = sorted({int(i["line"]) for i in items if i["file"] == "logic.py" and i["line"]})
        details = ["logic.py " + ", ".join(map(str, locations[:4])) + "행"] if locations else []
        times = sum(int(i.get("count", 0)) for i in items if i["kind"] == "repeated")
        if times:
            details.append(f"최근 24시간 반복 {times}회")
        add(primary["tool"], primary["kind"], group["id"], " · ".join(details) or "동시 쓰기 경로 확인",
            group["id"], group.get("title"))
    for r in lint["reports"]:
        if r["status"] == "healthy":
            continue
        name, metrics = r["tool"], r.get("metrics") or {}
        if r["status"] == "error":
            add(name, "error", "syntax", "logic.py 파싱 실패")
        if metrics.get("uncertain"):
            add(name, "uncertain", "payment", f"미확정 {int(metrics['uncertain'])}건")
        if (metrics.get("measured", 0) >= 3 and metrics.get("success_rate") is not None
                and metrics["success_rate"] < 70):
            add(name, "runtime", "fail", f"측정 {int(metrics['measured'])}건 중 실패 {int(metrics['fail'])}건")
        if r.get("live_anomaly_count"):
            add(name, "anomaly", "sales", f"응대 이상 {int(r['live_anomaly_count'])}건")
        if (r.get("lines", 0) >= 600 or r.get("bytes", 0) >= 120000 or r.get("regex_calls", 0) >= 30
                or r.get("max_func", {}).get("lines", 0) >= 150):
            add(name, "size", "structure",
                f"{int(r['lines'])}줄 · 최대 함수 {int(r['max_func']['lines'])}줄 · 정규식 {int(r['regex_calls'])}회")
    return sorted(rows, key=lambda row: row["review"])


def publish(root, lint, now):
    from tool_versions import atomic
    project = root / "project"
    rows = cases(project, lint, now)
    feed = root / "tool-forge/gonari-signals/current.json"
    payload = {"ts": now, "items": rows, "pid": json.loads((project/"logs/mind-liveness.json").read_bytes())["pid"]}
    atomic(feed, json.dumps(payload, ensure_ascii=False, allow_nan=False).encode())
    return {"items": rows, "ts": now}

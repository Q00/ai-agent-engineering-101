"""Shop-only window trigger; all purchasing stays in the verified Toolbox."""
from collections import Counter
import json
import math
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone

MARKET = "https://market.ourolabs.ai"
POLICY_RULES = (
    "사입 상태(allow_restock)는 과거 메모나 기억으로 판단하지 말고 매 턴 "
    "policy.json/restock_candidates의 현재 값으로 판단하세요. "
    "사입 실행은 입고창당 supply_batch 1회이며, supply_stock 순차 호출은 하지 않습니다. "
    "자동 실행 결과가 있으면 같은 창에서 수동 실행을 반복하지 마세요. "
    "OFF는 사입 실행만 금지하며 읽기 전용 상태 재확인은 허용됩니다. "
    "숫자 기한 조건은 손님이 직접 지정했을 때만 적용하며, 조건 미달 재고는 품절로 안내하지 않습니다."
)
CURRENT_TOOLS = {"restock_candidates", "supply_batch", "supply_stock"}


def bounded(path, limit):
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("oversize state")
    return json.loads(raw)


def policy(root):
    try:
        value = bounded(root / "policy.json", 65536).get("allow_restock")
        return value if type(value) is bool else None
    except (OSError, ValueError, AttributeError):
        return None


def status_prefix(root, now=None):
    now = time.time() if now is None else now
    path = root.parent / "tool-forge/approved-forge/state/restock-status.json"
    state = "unknown"
    try:
        status = bounded(path, 4096)
        if abs(now - path.stat().st_mtime) <= 15 and type(status.get("open")) is bool:
            state = "open" if status["open"] else "closed"
    except (OSError, ValueError, AttributeError):
        pass
    stamp = datetime.fromtimestamp(now, timezone(timedelta(hours=9))).isoformat(timespec="seconds")
    return (f"현재 사입 정책: allow_restock={json.dumps(policy(root))}; 확인={stamp}; 입고창={state}. "
            "사입 상태는 이 값이 메모보다 우선합니다.")


def observation(name, out, root):
    if name not in CURRENT_TOOLS:
        return out, ""
    prefix = status_prefix(root)
    result = out.get("result") if isinstance(out, dict) else None
    if isinstance(result, dict) and result.get("blocked") == "allow_restock=false":
        result = {**result, "message": "사입 실행만 금지. 읽기 전용 상태 재확인은 허용됩니다."}
        out = {**out, "result": result}
    return out, prefix


def window(state, now):
    if not isinstance(state, dict) or state.get("open") is not True:
        return None
    start, end, sampled = (state.get(k) for k in ("opens_at", "closes_at", "now"))
    if not all(type(n) in (int, float) and math.isfinite(n) for n in (start, end, sampled)):
        return None
    return (int(start), end) if start <= sampled < end and abs(sampled - now) <= 15 and start <= now < end else None


def reservation_clear(root, now):
    try:
        rows = bounded(root / "reserved_units.json", 512 * 1024)
        return isinstance(rows, dict) and all(isinstance(row, dict)
                    and type(row.get("until")) in (int, float) and 0 <= row["until"] <= now
                    for row in rows.values())
    except (OSError, ValueError):
        return False


def summary(out, start):
    handler = out.get("_handler") or {}
    result = out.get("result") or {}
    if not isinstance(result, dict):
        result = {}
    rows = result.get("rows") or result.get("results") or []
    safe_rows = []
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        item = {k: row[k] for k in ("qty_requested", "qty", "confirmed_credits", "goods_credits",
                                   "storage_credits", "quote_429_count")
                if type(row.get(k)) in (int, float) and math.isfinite(row[k]) and row[k] >= 0}
        for k in ("sku", "status", "grade", "reason"):
            v = row.get(k)
            if isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9_]{1,48}", v):
                item[k] = v
        safe_rows.append(item)
    reported_cost = {k: result[k] for k in ("confirmed_total_credits", "uncertain_total_credits")
                     if type(result.get(k)) in (int, float) and math.isfinite(result[k])}
    return dict(window=start, ok=out.get("ok") is True and result.get("ok") is True,
                version=handler.get("version"), sha=handler.get("sha"),
                blocked=result.get("blocked") if result.get("blocked") in
                ("closed", "allow_restock=false", "cash_floor", "unresolved_prior_payment") else None,
                statuses=dict(Counter(row.get("status", "unknown") for row in safe_rows)),
                quote_429=sum(row.get("quote_429_count", 0) for row in safe_rows),
                runner_error=out.get("ok") is not True, payments_reported=bool(out.get("payments_sent")),
                **reported_cost, rows=safe_rows)


class AutoRestock:
    def __init__(self, toolbox, mind, client, log, *, clock=time.time, mono=time.monotonic):
        self.toolbox, self.mind, self.client, self.log = toolbox, mind, client, log
        self.clock, self.mono = clock, mono
        self.root = toolbox.root
        self.claims = self.root / ".kit" / "auto-restock"
        self.notice_lock = threading.Lock()
        self.notice = None

    def model_notice(self):
        with self.notice_lock:
            return self.notice

    def ack_notice(self, notice):
        with self.notice_lock:
            if self.notice is notice:
                self.notice = None

    def busy(self):
        return self.mind.customers_busy() or not reservation_clear(self.root, self.clock())

    def tick(self):
        if policy(self.root) is not True or self.busy():
            return
        response = self.client.get(MARKET + "/api/restock", timeout=4)
        if response.status_code != 200:
            return
        active = window(response.json(), self.clock())
        if not active or active[1] - self.clock() < 25:
            return
        start, end = active
        path = self.claims / f"{start}.json"
        if path.exists():
            return
        bundle = self.toolbox.restock_bundle()
        if bundle is None:
            return
        claimed = False

        def defer():
            nonlocal claimed
            if policy(self.root) is not True or self.busy() or end - self.clock() < 25:
                return True
            self.claims.mkdir(exist_ok=True)
            try:
                with path.open("xb") as stream:
                    stream.write(json.dumps({"window": start, "bundle_sha": bundle}).encode())
                    stream.flush()
                    os.fsync(stream.fileno())
            except FileExistsError:
                return True
            claimed = True
            return False

        out = self.toolbox.call("supply_batch", {}, required_bundle=bundle, defer_if=defer,
                                deadline=self.mono() + max(0, end - self.clock()))
        if not claimed:
            return
        report = summary(out, start)
        self.mind.step_log({"action": "supply_batch_auto", "args": {}, "observation": report})
        self.log("[auto-restock] " + json.dumps(report, separators=(",", ":")))
        with self.notice_lock:
            self.notice = (f"입고창 자동 사입 결과: {report['statuses']}; "
                           f"확정 지출 {report.get('confirmed_total_credits', 0)}; "
                           f"429 {report['quote_429']}; 실패={report['runner_error'] or not report['ok']}.")

    def loop(self, stop):
        while not stop.is_set():
            try:
                self.tick()
            except Exception as exc:
                self.log(f"[auto-restock] deferred: {type(exc).__name__}")
            stop.wait(4)

"""Read-only Shop policy context. This module cannot dispatch tools."""
from datetime import datetime, timedelta, timezone
import json
import time

KST = timezone(timedelta(hours=9))
POLICY_RULES = (
    "사입 상태는 기억이나 과거 메모가 아니라 매 턴 현재 policy.json/restock_candidates 값을 따르세요. "
    "입고창이 열리고 allow_restock=true이면 판매매니저가 supply_batch를 창당 1회 직접 호출하세요. "
    "supply_stock 순차 호출 금지. OFF는 사입 실행만 금지하며 읽기 전용 상태 재확인은 허용됩니다.\n"
    "숫자 기한 조건은 손님이 직접 지정했을 때만 적용하며, 조건 미달 재고는 품절로 안내하지 않습니다."
)


def read(path, limit):
    try:
        with path.open("rb") as stream:
            raw = stream.read(limit + 1)
        data = json.loads(raw) if len(raw) <= limit else None
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def status_prefix(root, now=None):
    now = time.time() if now is None else now
    live = read(root / "policy.json", 65536).get("allow_restock")
    live = live if type(live) is bool else None
    path = root.parent / "tool-forge/approved-forge/state/restock-status.json"
    state = "unknown"
    try:
        if abs(now - path.stat().st_mtime) <= 15:
            status = read(path, 4096)
            if type(status.get("open")) is bool:
                state = "open" if status["open"] else "closed"
    except OSError:
        pass
    stamp = datetime.fromtimestamp(now, KST).isoformat(timespec="seconds")
    return (f"현재 사입 정책: allow_restock={json.dumps(live)}; 확인={stamp}; 입고창={state}. "
            "사입 상태는 이 값이 메모보다 우선합니다.")


def observation(name, out, root):
    if name not in {"restock_candidates", "supply_batch", "supply_stock"}:
        return out, ""
    prefix = status_prefix(root)
    result = out.get("result") if isinstance(out, dict) else None
    if isinstance(result, dict) and result.get("blocked") == "allow_restock=false":
        out = {**out, "result": {**result, "message": "사입 실행만 금지. 읽기 전용 상태 재확인은 허용됩니다."}}
    return out, prefix

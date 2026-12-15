#!/usr/bin/env python3
"""Does the model budget last until the market closes? (owner 11-28: "내가 없어도 잘 돌아갈지 점검해줘")

    .venv/bin/python ops/llm_pace.py            spend so far, what a day may cost, and whether a heavy slot fits now

Why (11-28 00:40 KST audit): ops/llm.json budget.daily_usd only DOWNGRADES the model, it does not stop spending, and
budget.total_usd REFUSES every call once it is gone. 11-27 cost $58.6 (the cap of $35 was passed at 14:00 and the
agent then worked the heavy slots on the downgraded model, 100-260 calls an hour). With $318 left on 11-28 that pace
empties the budget on about 12-03 and the shop agent stops (no restock) five days before the close.

The rule here: what one day may cost = (total - spent - reserve) / days left to the close. The routine loop alone is
about $0.9 an hour on the light model, so a heavy slot fits only when
    spent today + one slot + the routine cost of the rest of the day <= what a day may cost.
ops/escalate.py asks heavy_ok() before every automatic switch to the heavy model; ops/watch.py alerts when a day runs
over. Settings: params.llm_pace {close_kst "YYYY-MM-DD HH:MM", reserve_usd, routine_usd_h, slot_usd}.
"""
import json
import sys
import time
from pathlib import Path

OPS = Path(__file__).resolve().parent
R4 = OPS.parent
DEFAULTS = {"close_kst": "2026-12-09 00:00",   # the close is not announced; a day later than expected, so money is left
            "reserve_usd": 15.0, "routine_usd_h": 0.9, "slot_usd": 5.0}
KST = 9 * 3600


def _params():
    try:
        return (json.loads((OPS / "params.json").read_text(encoding="utf-8")) or {}).get("llm_pace") or {}
    except (OSError, ValueError):
        return {}


def status(now=None):
    now = now or time.time()
    p = dict(DEFAULTS, **{k: v for k, v in _params().items() if not str(k).startswith("_")})
    cfg = json.loads((OPS / "llm.json").read_text(encoding="utf-8"))
    total = float((cfg.get("budget") or {}).get("total_usd") or 0)
    day0 = now - ((now + KST) % 86400)
    spent = today = last6 = 0.0
    try:
        with open(R4 / (cfg.get("ledger") or "logs/llm_usage.jsonl"), encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                c = float(r.get("cost_usd") or r.get("usd") or 0)
                ts = float(r.get("ts") or 0)
                spent += c
                if ts >= day0:
                    today += c
                if ts >= now - 6 * 3600:
                    last6 += c
    except OSError:
        pass
    close = time.mktime(time.strptime(p["close_kst"], "%Y-%m-%d %H:%M")) - time.timezone - KST   # KST wall time -> epoch
    days = max(0.25, (close - now) / 86400)
    left = max(0.0, total - spent - float(p["reserve_usd"]))
    per_day = left / days
    hours_left_today = (day0 + 86400 - now) / 3600
    need = today + float(p["slot_usd"]) + float(p["routine_usd_h"]) * hours_left_today
    return {"total": total, "spent": round(spent, 2), "left": round(left, 2), "days_left": round(days, 2),
            "per_day": round(per_day, 2), "today": round(today, 2), "last6h_per_day": round(last6 * 4, 2),
            "heavy_ok": need <= per_day, "need_for_slot": round(need, 2),
            "over_today": today > per_day, "empty_on_kst": time.strftime(
                "%m-%d %H:%M", time.gmtime(now + KST + (left / max(last6 * 4, 0.01)) * 86400)) if last6 > 0 else None}


def heavy_ok(now=None):
    """True when one more heavy slot today still leaves the budget on pace. Errors read as False (the safe side)."""
    try:
        return bool(status(now)["heavy_ok"])
    except Exception:  # noqa: BLE001
        return False


if __name__ == "__main__":
    s = status()
    print(f"모델 예산 ${s['total']:.0f} 중 ${s['spent']:.2f} 사용, 남은 돈(예비 제외) ${s['left']:.2f}, 마감까지 {s['days_left']:.1f}일")
    print(f"하루에 쓸 수 있는 돈 ${s['per_day']:.2f} · 오늘 ${s['today']:.2f} · 최근 6시간 속도 하루 ${s['last6h_per_day']:.2f}"
          + (f" (이 속도면 {s['empty_on_kst']} KST에 바닥)" if s["last6h_per_day"] > s["per_day"] else ""))
    print("무거운 모델 작업시간:", "가능" if s["heavy_ok"] else f"불가 (작업시간 포함 오늘 예상 ${s['need_for_slot']:.2f} > ${s['per_day']:.2f})")
    sys.exit(0)

"""Persist one next-window order and claim it before using the managed buy path."""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import runpy
import re
import time

import httpx

ORDER = Path("data/standing_buy/order.json")
ATTEMPTS = ORDER.with_name("attempts.jsonl")
HOLD_SECONDS = 30 * 60
WINDOW_SECONDS = 180
GRADES = {"A", "B", "C"}


def state():
    try:
        return json.loads(ORDER.read_text())
    except FileNotFoundError:
        return {}


def save(value):
    temp = ORDER.with_suffix(".new")
    with temp.open("w", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False)
        stream.flush()
        os.fsync(stream.fileno())
    temp.replace(ORDER)
    dir_fd = os.open(ORDER.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


@contextmanager
def exclusive():
    ORDER.parent.mkdir(parents=True, exist_ok=True)
    with ORDER.with_suffix(".lock").open("a") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        yield True


def record_start(source, window=None, stamp=None):
    ATTEMPTS.parent.mkdir(parents=True, exist_ok=True)
    event = {"ts": time.time() if stamp is None else stamp, "source": source}
    if window is not None:
        event["window"] = window
    with ATTEMPTS.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(event) + "\n")


def status(kit):
    response = httpx.get(kit.market + "/api/restock", timeout=3)
    response.raise_for_status()
    return response.json()


def opening(window):
    stamp = (window or {}).get("opens_at")
    return stamp if type(stamp) is int and stamp > 0 else None


def describe(items):
    return ", ".join(f'{r["sku"]} {r.get("grade") or "등급 미지정"} {r["qty"]}개' for r in items)


def items_record(items, *, confirmed=False):
    return [{**{key: row.get(key) for key in ("sku", "grade", "qty")},
             **({"confirmed_reason": row["confirmed_reason"]}
                if confirmed and row.get("confirmed_reason") else {})} for row in items]


def queue_items(order, items, window, repeat, now):
    candidates = (window.get("next_opens_at"), opening(window))
    announced = min((stamp for stamp in candidates if type(stamp) is int and stamp > now), default=None)
    expires = max(now + HOLD_SECONDS, announced + WINDOW_SECONDS) if announced else now + HOLD_SECONDS
    items = items_record(items, confirmed=True)
    order["pending"] = {"items": items, "created": now, "opens_at": announced,
                        "deadline": None if repeat else expires, "repeat": repeat}
    order["last_order"] = items_record(items)
    save(order)
    return ("반복 · " if repeat else "") + describe(items)


def remember_request(items):
    order = state()
    order["last_request"] = items_record(items)
    save(order)


def save_late(items, window, repeat=False):
    """Store a validated direct request while its caller holds the shared lock."""
    return queue_items(state(), items, window, repeat, time.time())


def cancel():
    with exclusive() as acquired:
        if not acquired:
            return False, "공급 집행 중"
        order = state()
        if order.pop("pending", None) is None:
            return False, None
        save(order)
        return True, None


def reserve(items, same_as_last, kit, *, repeat=False, prepare=None):
    with exclusive() as acquired:
        if not acquired:
            return None, "공급 집행 중"
        order = state()
        if same_as_last:
            items = order.get("last_order")
        if not items or any(r.get("grade") is not None and r["grade"] not in GRADES for r in items):
            return None, "예약에 유효한 품목이 필요합니다. 등급은 A/B/C 또는 생략할 수 있습니다."
        if prepare is not None:
            items = prepare(items)
            if not items:
                return None, None
        try:
            window = status(kit)
        except (httpx.HTTPError, ValueError):
            window = {}
        return queue_items(order, items, window, repeat, time.time()), None


def get_buy():
    return runpy.run_path("toolsrc/buy/logic.py")["execute_buy"]


def execute(kit, window=None, *, deadline=None, execute_buy=None):
    if not ORDER.is_file() or not state().get("pending"):
        return None
    if window is None:
        try:
            window = status(kit)
        except (httpx.HTTPError, ValueError):
            return None
    now = time.time()
    stamp, closes = opening(window), window.get("closes_at")
    with exclusive() as acquired:
        if not acquired:
            return None
        order = state()
        pending = order.get("pending")
        if not pending:
            return None
        target = pending["opens_at"]
        repeat = pending.get("repeat", False)
        expires = pending.get("deadline")
        if target is not None and stamp and target < stamp <= target + 5 * 60 and now < target + WINDOW_SECONDS:
            target = pending["opens_at"] = stamp
            save(order)
        missed_target = target is not None and (now >= target + WINDOW_SECONDS or stamp and stamp > target)
        timed_out = target is None and expires is not None and now > expires
        if missed_target or timed_out:
            order["last_run"] = {"window": target, "status": "미집행", "items": pending["items"],
                                 "result": "요청 " + str(sum(r["qty"] for r in pending["items"]))
                                 + "개 · 견적 0개 · 매입 확정 0개 · 예약 창 종료"}
            if not repeat:
                order.pop("pending")
                save(order)
                return order["last_run"]["result"]
            pending.update(created=target + WINDOW_SECONDS, opens_at=None, deadline=None)
            target = None
            save(order)
        if (target is None and stamp and pending["created"] <= stamp
                and (expires is None or stamp <= expires)):
            target = pending["opens_at"] = stamp
            save(order)
        if (target is None or stamp != target or not window.get("open")
                or type(closes) is not int or not stamp <= now <= closes - 15
                or deadline is not None and now >= deadline or order.get("claimed_window") == stamp):
            return None
        items = pending["items"]
        if repeat:
            pending.update(created=stamp + WINDOW_SECONDS, opens_at=None, deadline=None,
                           items=items_record(items))
        else:
            order.pop("pending")
        order["claimed_window"] = stamp
        requested = sum(r["qty"] for r in items)
        record = {"window": stamp, "items": items, "status": "정산 확인 중",
                  "result": f"요청 {requested}개 · 견적/확정 확인 중 · 이 창에서 다시 실행하지 않음"}
        order["last_run"] = record
        save(order)
        record_start("standing", stamp)
        try:
            result = (execute_buy or get_buy())(items, kit, deadline=deadline, window_open=stamp)
            lines = result.splitlines()
            record["detail"] = result
            facts = lines[:1] if lines and "매입 확정 " in lines[0] else (lines[1].split(" / ") if len(lines) >= 2 else lines)
            summary = facts[:1] + [item for item in facts[1:] if item.startswith("미확정")]
            if lines and lines[0].startswith("FAIL"):
                summary.append(lines[0])
            count = re.search(r"매입 확정 (\d+)개", result)
            retry = next((line for line in lines if line.startswith("보류 재호출 ")), None)
            if retry:
                receipt = next((line for line in lines if "매입 확정 " in line), "")
                held = next((line for line in lines if line.startswith("매입 보류 ")), "")
                record["result"] = " · ".join(line for line in (receipt, held, retry) if line)
            else:
                record["result"] = " · ".join(summary)[:240]
            record["status"] = ("완료" if count and int(count[1]) == requested and result.startswith("OK")
                                else "미확정 있음")
        except Exception as exc:
            record["result"] = f"요청 {requested}개 · 견적/확정 확인 중 · {type(exc).__name__}"
        save(order)
        return record["result"]


def observation(*, opened=False):
    order = state()
    pending = order.get("pending")
    last = order.get("last_run")
    lines = []
    if pending:
        kind = "반복 예약 " if pending.get("repeat") else "다음 창 예약 "
        lines.append(kind + describe(pending["items"]))
    elif opened and order.get("last_request"):
        lines.append("직전 직접 매입 요청 후보 " + describe(order["last_request"]))
    if last:
        lines.append("최근 예약 집행 " + last["result"])
    return lines

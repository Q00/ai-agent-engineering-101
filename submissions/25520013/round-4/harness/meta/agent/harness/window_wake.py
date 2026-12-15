"""Prompt the already running official kit when an announced supply window is imminent."""
import fcntl
import json
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.request import Request, urlopen

LEAD_SECONDS = 25
ROOT = Path(__file__).resolve().parents[3]
STATE = "meta/agent/cache/window_wake.json"
JOURNAL = "agent/data/standing_buy/window_wake.jsonl"


def read(path):
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def api_status():
    from scorecard import get
    return get("/api/restock")


def save(path, data):
    temporary = path.with_suffix(".next")
    temporary.write_text(json.dumps(data))
    temporary.replace(path)


def pending(root):
    return read(root / "agent/data/standing_buy/order.json").get("pending") or {}


def log(root, **event):
    path = root / JOURNAL
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as stream:
        stream.write(json.dumps(dict(event, ts=time.time())) + "\n")


def arm(root, now):
    tool = root / "agent/toolsrc/buy/logic.py"
    if not tool.is_file() or "SCHEDULE_STANDING = True" not in tool.read_text():
        return
    state_path = root / STATE
    with state_path.with_suffix(".lock").open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state = read(state_path)
        planned = state.get("window") or {}
        cached = (read(root / "agent/data/look.json").get("window") or {})
        opening = cached.get("opens_at")
        if type(opening) is int and opening > now+95:
            return
        closes = planned.get("closes_at", 0)
        if planned.get("open") and type(closes) is int and now < closes:
            return
        window = api_status()
        current = window.get("opens_at")
        if type(current) is not int or now > current + 60 or current - now > 95:
            save(state_path, dict(state, window=window))
            return
        spawned = state.get("spawned") if state.get("stamp") == current else []
        phases = (["before"] if now < current else []) + (["open"] if pending(root) else [])
        for phase in phases:
            if phase in (spawned or []):
                continue
            subprocess.Popen([sys.executable, str(Path(__file__).resolve()), str(current), phase], cwd=root,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
            spawned = [*(spawned or []), phase]
        save(state_path, dict(window=window, stamp=current, spawned=spawned or []))


def fire(root, opens, phase):
    when = opens - LEAD_SECONDS if phase == "before" else opens + 4
    time.sleep(max(0, when-time.time()))
    if not opens-LEAD_SECONDS-2 <= time.time() <= opens + 70:
        return
    window = api_status()
    if window.get("opens_at") != opens:
        log(root, phase=phase, window=opens, result="supply time changed")
        return
    if phase == "open" and (not pending(root) or not window.get("open")):
        return
    source = (root / "market-kit/miniapp.py").read_text()
    cookie = re.search(r'''^COOKIE = ["']([^"']+)["']''', source, re.MULTILINE)
    if not cookie:
        return
    key = (root / "agent/.kit/app.key").read_text().strip()
    text = "공급 창 시각 점검입니다. 지금 look을 한 번 호출해 공급과 저장된 예약 집행 결과를 관찰해 주세요."
    packet = json.dumps({"user": "공급시각", "text": text}, ensure_ascii=False).encode()
    request = Request("http://127.0.0.1:8800/api/chat", data=packet,
                      headers={"Cookie": f"{cookie[1]}={key}", "Content-Type":"application/json"}, method="POST")
    log(root, phase=phase, window=opens, result="requested official kit")
    try:
        with urlopen(request, timeout=125) as response:
            log(root, phase=phase, window=opens, result=f"local HTTP {response.status}")
    except OSError as exc:
        log(root, phase=phase, window=opens, result=type(exc).__name__)


if __name__ == "__main__":
    sys.path[:0] = list(map(str, [ROOT / "meta/agent", ROOT / "meta"]))
    try:
        fire(ROOT, int(sys.argv[1]), sys.argv[2])
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        log(ROOT, result=type(exc).__name__)

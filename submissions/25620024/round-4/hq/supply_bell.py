#!/usr/bin/env python3
"""HQ SCM bell (code only): tell the branch manager the moment a wholesale window opens.

    python supply_bell.py --dir <round-4 dir>

Started by the 20-minute HQ run. The windows drift (about every 20-21 minutes, 3 minutes long) and the branch manager
missed several while it slept or was writing a post (11-25: 14:03, 19:44 nearly; eggs stood at 0). This waits for the
next opening on the public /api/restock, then sends one chat message through the mini app, the owner's door. One
ring per window (hq/bell_state.json). It buys nothing itself: the manager runs the supply tool.
"""
import argparse, json, time, urllib.request
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--market", default="https://market.ourolabs.ai")
    ap.add_argument("--app", default="http://127.0.0.1:8800")
    a = ap.parse_args()
    root = Path(a.dir)
    plan = json.loads((root / "data" / "buy_plan.json").read_text(encoding="utf-8"))
    if not plan.get("items"):
        return
    state_p = root / "hq" / "bell_state.json"
    try: rung = json.loads(state_p.read_text(encoding="utf-8")).get("rung", 0)
    except (OSError, ValueError): rung = 0
    deadline = time.time() + 19 * 60
    while time.time() < deadline:
        with urllib.request.urlopen(urllib.request.Request(a.market + "/api/restock", headers={"user-agent": "amazone-hq-scm"}), timeout=20) as r:
            w = json.load(r)
        opens = float(w.get("opens_at") or 0)
        if w.get("open") and opens > rung:
            break
        wait = opens - time.time() if opens > time.time() else 20
        if wait > deadline - time.time():
            return                                        # the next run will ring
        time.sleep(max(2, min(wait + 3, 60)))
    else:
        return
    state_p.write_text(json.dumps({"rung": opens, "at": int(time.time())}), encoding="utf-8")
    names = ", ".join(f"{i['name'][:10]} {i['qty']}개" for i in plan["items"][:6])
    text = f"[본사 알림] 도매 창이 열렸습니다(3분). 다른 일보다 먼저 지금 supply를 실행하세요. 계획: {names}."
    key = (root / ".kit" / "app.key").read_text(encoding="utf-8").strip()
    req = urllib.request.Request(a.app + "/api/chat", data=json.dumps({"user": "본사-SCM", "text": text}).encode(),
                                 headers={"content-type": "application/json", "cookie": f"miniapp_access={key}"})
    try: urllib.request.urlopen(req, timeout=100).read()
    except Exception: pass


if __name__ == "__main__":
    main()

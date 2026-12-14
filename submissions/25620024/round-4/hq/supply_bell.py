#!/usr/bin/env python3
"""HQ SCM bell (code only): tell the branch manager the moment a wholesale window opens.

    python supply_bell.py --dir <round-4 dir>

Started by the 20-minute HQ run. The windows drift (about every 20-21 minutes, 3 minutes long) and the branch manager
missed several while it slept or was writing a post (11-25: 14:03, 19:44 nearly; eggs stood at 0). This waits for the
next opening on the public /api/restock, then sends one chat message through the mini app, the owner's door. One
ring per window (hq/bell_state.json). It buys nothing itself: the manager runs the supply tool.
"""
import argparse, json, os, sys, time, urllib.request
from pathlib import Path

LIVE = "/home/market/ai-agent-engineering-101/submissions/25620024/round-4"


def is_live(d):
    """23:4x (diagnosis): a dry run on a copy (/tmp/mp, 23:1x) started a bell for the copy. Only the shop's own folder rings."""
    return os.path.realpath(str(d)) == os.path.realpath(LIVE)


assert not is_live("/tmp/mp") and not is_live("/tmp/g4") and is_live(LIVE + "/")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--market", default="https://market.ourolabs.ai")
    ap.add_argument("--app", default="http://127.0.0.1:8800")
    a = ap.parse_args()
    if not is_live(a.dir):
        print(f"[supply_bell] {a.dir} is not the shop's folder: no bell, nothing bought"); sys.exit(3)
    root = Path(a.dir)
    plan = json.loads((root / "data" / "buy_plan.json").read_text(encoding="utf-8"))
    # One line a window, also when nothing is planned (diagnosis 11-27): windows = lines shows the judgment ran every time.
    try:
        with urllib.request.urlopen(urllib.request.Request(a.market + "/api/restock", headers={"user-agent": "amazone-hq-scm"}), timeout=20) as r:
            oa = float(json.load(r).get("opens_at") or 0)
        lp = root / "hq" / "window_log.jsonl"
        last = json.loads(lp.read_text(encoding="utf-8").splitlines()[-1]).get("window_opens_at") if lp.exists() and lp.stat().st_size else None
        if oa and oa != last:
            why = "; ".join(f"{k}: {v['verdict']} (bought {v['bought_6h']}, sold {v['sold_6h']}, A/B {v.get('ab_on_shelf')})" for k, v in (plan.get("judgment") or {}).items())
            with lp.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"ts": int(time.time()), "window_opens_at": oa, "plan_items": len(plan.get("items") or []),
                                    "lines": [[i["sku"], i["qty"]] for i in plan.get("items") or []], "why": why[:400]}, ensure_ascii=False) + "\n")
    except Exception as e:
        print(f"[supply_bell] plan log skipped: {type(e).__name__}: {e}")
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
        # Owner 11-27: the manager's judgment comes before the window, not in it. The ring goes out 90 seconds early with
        # the six-hour facts of every line; the supply tool waits for the opening and buys by the rules, less what was held.
        if opens > rung and (w.get("open") or 0 < opens - time.time() <= 90):
            break
        wait = opens - time.time() if opens > time.time() else 20
        if wait > deadline - time.time():
            return                                        # the next run will ring
        time.sleep(max(2, min(wait - 85, 60)))
    else:
        return
    state_p.write_text(json.dumps({"rung": opens, "at": int(time.time())}), encoding="utf-8")
    j = plan.get("judgment") or {}
    names = " / ".join(f"{i['name'][:10]} {i['qty']}개(SKU {i['sku']}" + (", 사장님이 승인한 시험 매입: 주력이 아니어도 보류하지 않습니다" if str(i.get("why", "")).startswith("trial") else ", 잘 팔려서 진열이 비었음: 보류할 수 없습니다" if i.get("no_hold") else "") + (f", 6시간 매입 {j[i['sku']]['bought_6h']}·판매 {j[i['sku']]['sold_6h']}·A·B 진열 {j[i['sku']]['ab_on_shelf']}" if i["sku"] in j else "") + ")"
                       for i in plan["items"][:6])
    left = int(opens - time.time())
    text = (f"[본사 알림] 도매 창이 {'열렸습니다(3분)' if left <= 0 else f'{left}초 뒤 열립니다'}. 계획: {names}. "
            "판단해 주세요: 지금 사면 안 될 품목(안 팔리는데 또 사는 것, 손님 반응이 나쁜 것)이 있으면 supply {\"hold\":[\"SKU\"],\"why\":\"한 줄\"}, "
            "없으면 supply {} 를 지금 바로 부르세요. 도구가 창이 열릴 때까지 기다렸다가 규칙대로 삽니다. 품목 추가나 증량은 할 수 없습니다.")
    key = (root / ".kit" / "app.key").read_text(encoding="utf-8").strip()
    req = urllib.request.Request(a.app + "/api/chat", data=json.dumps({"user": "본사-SCM", "text": text}).encode(),
                                 headers={"content-type": "application/json", "cookie": f"miniapp_access={key}"})
    try: urllib.request.urlopen(req, timeout=100).read()
    except Exception as e: print(f"[supply_bell] chat to the branch manager failed: {type(e).__name__}: {str(e)[:120]}")   # 11-30: never silent
    nudge(root, a.app, key, opens, state_p)


def started(book_lines, opens):
    """True when the supply tool logged a restock start for this window (supply v32+ writes one in data/book.jsonl)."""
    for l in reversed(book_lines):
        if '"restock"' not in l: continue
        try: r = json.loads(l)
        except ValueError: continue
        if r.get("type") == "restock" and r.get("at") == "start" and float(r.get("ts") or 0) >= opens - 120: return True
    return False


assert started(['{"type": "restock", "at": "start", "ts": 1000}'], 1050) and not started(['{"type": "restock", "at": "start", "ts": 700}'], 1050) and not started([], 1)


def nudge(root, app, key, opens, state_p):
    """12-05 21:3x (diagnosis): at 21:00 the manager wrote it would buy and never called supply; the window was lost and 새청무
    and 쌀2kg stood empty. 25 s after the opening, with no restock start in the book, one more message asks for the call itself.
    Once a window (bell_state fallback_rung). The shop tool that answers A2A has no payment right, so HQ cannot buy by itself."""
    wait = opens + 25 - time.time()
    if wait > 0: time.sleep(min(wait, 200))
    try: st = json.loads(state_p.read_text(encoding="utf-8"))
    except (OSError, ValueError): st = {}
    if st.get("fallback_rung") == opens: return
    try: lines = (root / "data" / "book.jsonl").read_text(encoding="utf-8").splitlines()[-400:]
    except OSError: lines = []
    if started(lines, opens): return
    st["fallback_rung"] = opens; state_p.write_text(json.dumps(st), encoding="utf-8")
    text = ("[본사 알림 · 재요청] 도매 창이 열렸는데 supply 호출 기록이 없습니다. 글로 답하지 말고 지금 supply {} 도구를 실제로 호출해 주세요. "
            "보류할 품목이 있으면 supply {\"hold\":[\"SKU\"],\"why\":\"한 줄\"}. 창은 3분입니다.")
    for i in range(4):                                    # the manager may be busy; a few tries inside the window
        req = urllib.request.Request(app + "/api/chat", data=json.dumps({"user": "본사-SCM", "text": text}).encode(),
                                     headers={"content-type": "application/json", "cookie": f"miniapp_access={key}"})
        try: body = urllib.request.urlopen(req, timeout=100).read().decode()[:300]
        except Exception as e: print(f"[supply_bell] nudge failed: {type(e).__name__}: {str(e)[:120]}"); return
        if "busy" not in body: print(f"[supply_bell] nudge sent for the window at {int(opens)}"); return
        time.sleep(15)


if __name__ == "__main__":
    main()

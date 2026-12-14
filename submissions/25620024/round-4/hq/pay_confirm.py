#!/usr/bin/env python3
"""결제 확인 다리 (code only, no model): a payment gate asks the owner y/n on the mini app and waits for the button.

    python pay_confirm.py --dir <round-4 dir> --id <id> --ask "<question>" [--wait 300]   -> prints y, n or timeout

It writes app/pay_confirm.json; app/monitor.html shows it as a Y/N card. The owner's press is kept by the kit's
miniapp.save as app-data/pay_answer.json {id, answer, at} (page-token only, not shown to the branch manager).
If that save failed, the page falls back to a chat line from "사장님": "[결제 확인 답] #<id> Y|N ...", read here
from /api/state with the same access cookie as hq/monitor_feed.py.
Used by week-13/run.py --via miniapp (mock payment only; no money moves here).
Rule: no session or script ever writes app-data/pay_answer.json or a "[결제 확인 답]" line; only the owner's press answers.
"""
import argparse, json, re, sys, time, urllib.request
from pathlib import Path

APP = "http://127.0.0.1:8800"


def answer_of(chat, cid, since):
    """'y' or 'n' from the owner's newest answer to this id after `since`, else None."""
    pat = re.compile(r"^\[결제 확인 답\] #" + re.escape(cid) + r" ([YNyn])\b")
    for m in reversed(chat):
        if m.get("who") == "사장님" and m.get("ts", 0) >= since:
            hit = pat.match(str(m.get("text", "")))
            if hit:
                return hit.group(1).lower()
    return None


def saved_answer(rec, cid, since):
    """'y' or 'n' from the page's saved press (app-data/pay_answer.json) for this id after `since`, else None."""
    if isinstance(rec, dict) and rec.get("id") == cid and float(rec.get("at") or 0) >= since:
        a = str(rec.get("answer", "")).lower()
        return a if a in ("y", "n") else None
    return None


def saved(root):
    try:
        return json.loads((root / "app-data" / "pay_answer.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write(root, row):
    tmp = root / "app/pay_confirm.json.tmp"
    tmp.write_text(json.dumps(row, ensure_ascii=False), encoding="utf-8")
    tmp.replace(root / "app/pay_confirm.json")


def chat(root):
    key = (root / ".kit" / "app.key").read_text(encoding="utf-8").strip()
    req = urllib.request.Request(f"{APP}/api/state", headers={"cookie": f"miniapp_access={key}", "user-agent": "pay-confirm/1.0"})
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read()).get("chat") or []


def ask(root, cid, question, wait):
    now = time.time()
    row = {"id": cid, "ask": question[:300], "at": now, "expires": now + wait}
    write(root, row)
    while time.time() < row["expires"]:
        a = saved_answer(saved(root), cid, now - 5)
        if not a:
            try:
                a = answer_of(chat(root), cid, now - 5)
            except Exception:
                a = None   # the mini app restarting: keep waiting until the deadline
        if a:
            write(root, {**row, "answered": a, "answered_at": time.time()})
            return a
        time.sleep(2)
    write(root, {**row, "answered": "timeout", "answered_at": time.time()})
    return "timeout"


def selftest():
    c = [{"who": "사장님", "ts": 10, "text": "[결제 확인 답] #ab12 Y · 13주차"},
         {"who": "guest-1", "ts": 11, "text": "[결제 확인 답] #ab12 N"},
         {"who": "사장님", "ts": 3, "text": "[결제 확인 답] #old1 N"}]
    assert answer_of(c, "ab12", 0) == "y"           # a guest cannot answer
    assert answer_of(c, "ab12", 20) is None          # older than the question
    assert answer_of(c, "old1", 0) == "n" and answer_of(c, "zz", 0) is None
    assert answer_of([{"who": "사장님", "ts": 5, "text": "[결제 확인 답] #ab123 Y"}], "ab12", 0) is None
    assert saved_answer({"id": "ab12", "answer": "Y", "at": 10}, "ab12", 5) == "y"
    assert saved_answer({"id": "ab12", "answer": "Y", "at": 3}, "ab12", 5) is None     # an old press
    assert saved_answer({"id": "zz", "answer": "N", "at": 10}, "ab12", 5) is None      # another question
    assert saved_answer({"id": "ab12", "answer": "maybe", "at": 10}, "ab12", 5) is None
    assert saved_answer(None, "ab12", 0) is None and saved_answer([1], "ab12", 0) is None
    print("selftest ok")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir"); ap.add_argument("--id"); ap.add_argument("--ask")
    ap.add_argument("--wait", type=int, default=300)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        selftest(); sys.exit()
    if not (a.dir and a.ask and a.id and re.fullmatch(r"[\w-]{1,40}", a.id)):
        sys.exit("need --dir, --ask and --id ([A-Za-z0-9_-], up to 40)")
    out = ask(Path(a.dir), a.id, a.ask, max(30, min(a.wait, 1800)))
    print(out)
    sys.exit(0 if out in ("y", "n") else 2)

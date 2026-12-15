#!/usr/bin/env python3
"""Hourly check of the customers who left us a bad feeling, to the close (owner 12-13 ~12:20 KST: "응 그럼 그쪽으로 계속
보완하도록 해줘. 클로드 모델 있잖아" - no new strategy before the close, keep fixing the mistakes customers see, with the
shop's model).

For every bad feeling about yms979 in the last 2 hours, the exchange just before it (logs/talk.jsonl) is classified:
  repeat      we gave the same customer the same answer twice in a row (the handler did not move on)
  wrong_nc    "○○는 저희가 들여오지 않는 물건" named a word that is in a name on our shelf (we do sell it)
  contradict  one answer says an item came in and that it is not here ("들어왔어요" + "없어요")
  other       none of the above (stock-outs, price, taste): reported, not a code fix
A kind seen in 3+ bad exchanges opens ONE agent task (code_has marker FEELFIX<id>) with two real examples, when no
feel task is open, the last one is 3+ hours old and fewer than 4 were opened today; the task gets a Sonnet slot
(escalation.grant_now). state/feel_watch.json holds the last report; logs/feel_watch.jsonl one row per run.

    .venv/bin/python ops/feel_watch.py          # report only (no task)
    .venv/bin/python ops/feel_watch.py --act    # what the watch runs: report, and open a task when due
"""
import json
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import status as S  # noqa: E402

HOURS = 2
MIN_KIND = 3
GAP = 3 * 3600
MAX_DAY = 4
NC = re.compile(r"죄송해요, ([가-힣]{1,12}?)(?:은|는) 저희가 들여오지 않는 물건이에요")
HOW = {
    "repeat": ("같은 손님이 다시 물었는데 바로 앞과 똑같은 답을 되풀이합니다",
               "같은 손님에게 바로 앞 답과 같은 문장을 다시 보내지 마세요. 손님의 새 말에서 아직 답하지 않은 상품 낱말을 찾아 답하고, "
               "없으면 \"말씀하신 물건은 지금 저희 가게에 없어요\" 한 줄로 답하세요."),
    "wrong_nc": ("진열에 있는 상품을 '저희가 들여오지 않는 물건'이라고 답합니다",
                 "'들여오지 않는 물건' 줄에 넣을 낱말이 지금 진열 상품 이름(state/a2a_inv.json)에 들어 있으면 그 줄을 쓰지 말고 "
                 "그 상품의 제안을 내거나, A·B가 없으면 '지금은 다 팔렸어요'라고 답하세요."),
    "contradict": ("한 답 안에서 '들어왔어요'와 '없어요'가 함께 나옵니다",
                   "같은 답에 입고 안내('들어왔어요')와 '없어요' 줄이 함께 나오면, 실제 진열에 있는 쪽 하나만 남기세요."),
}


def _talk(cfg, since):
    out = defaultdict(list)
    try:
        lines = (cfg["dir"] / "logs" / "talk.jsonl").read_text(encoding="utf-8", errors="ignore").splitlines()[-20000:]
    except OSError:
        return out
    for ln in lines:
        try:
            j = json.loads(ln)
        except ValueError:
            continue
        if float(j.get("ts") or 0) >= since - 3600 and j.get("from"):
            out[j["from"]].append(j)
    return out


def classify(prev, last, shelf_blob):
    r, p = str(last.get("reply") or ""), str((prev or {}).get("reply") or "")
    if p and r and r.strip() == p.strip():
        return "repeat"
    for w in NC.findall(r):
        if len(w) >= 2 and w in shelf_blob:
            return "wrong_nc"
    if "들어왔어요" in r and "없어요" in r:
        return "contradict"
    return "other"


def run(cfg, act=False, now=None):
    now = now or time.time()
    import sqlite3
    db = sqlite3.connect(f"file:{cfg['state_dir']}/market.db?mode=ro", uri=True)
    since = now - HOURS * 3600
    rows = db.execute("select name, feeling_at, good, word from feelings where shop='yms979' and feeling_at>=?", (since,)).fetchall()
    bad = [r for r in rows if not r[2]]
    inv = (S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}
    shelf_blob = " ".join(str(u.get("name") or "") for u in inv.get("units") or [] if str(u.get("grade")) in ("A", "B"))
    talk = _talk(cfg, since)
    kinds, ex = Counter(), defaultdict(list)
    for name, at, _g, word in bad:
        xs = [j for j in talk.get(name, []) if j["ts"] <= at + 60]
        if not xs:
            continue
        k = classify(xs[-2] if len(xs) > 1 else None, xs[-1], shelf_blob)
        kinds[k] += 1
        ex[k].append({"who": name, "at": int(at), "word": word, "said": str(xs[-1].get("text") or "")[:110],
                      "reply": str(xs[-1].get("reply") or "")[:150]})
    rep = {"at": int(now), "hours": HOURS, "feelings": len(rows), "bad": len(bad),
           "bad_share": round(len(bad) / len(rows), 3) if rows else None, "kinds": dict(kinds),
           "examples": {k: v[:3] for k, v in ex.items()}, "task": None}
    st = S.read_json(cfg["state_dir"] / "feel_watch_state.json", {}) or {}
    due = [k for k in ("wrong_nc", "repeat", "contradict") if kinds[k] >= MIN_KIND]
    if act and due:
        import tasks as T
        open_ = [t for t in T.load(cfg) if t.get("status") == "open" and "FEELFIX" in json.dumps(t.get("args") or {})]
        day = time.strftime("%Y-%m-%d", time.gmtime(now + 9 * 3600))
        n_day = int((st.get("days") or {}).get(day, 0))
        if not open_ and now - float(st.get("last", 0)) >= GAP and n_day < MAX_DAY:
            k = due[0]
            what, how = HOW[k]
            mark = f"FEELFIX{int(now) % 100000}"
            eg = " / ".join(f"손님: \"{e['said'][:70]}\" → 우리: \"{e['reply'][:90]}\" (기분 '{e['word']}')" for e in ex[k][:2])
            text = (f"[사장 지시] (고칠 것은 하나, 손님 불만 자동 점검 {kinds[k]}건) {what}. 예: {eg}. 위치: 손님 응대 "
                    f"(state/a2a_new_v11.py 또는 state/shop_a2a_v50.py). 고칠 방법: {how} 완료 확인: 고친 코드에 {mark} 라는 "
                    f"글자가 있어야 합니다. 자체 시험: 위 예의 손님 말에 같은 답이 다시 나오지 않음. 다른 규칙은 바꾸지 마세요.")
            if len(text) <= 1300:
                t = T.add(cfg, text, check="code_has", args={"tool": "shop_a2a", "text": mark}, by="feel_watch")
                rep["task"] = t.get("id")
                st["last"] = now
                st.setdefault("days", {})[day] = n_day + 1
                S.write_json_atomic(cfg["state_dir"] / "feel_watch_state.json", st)
                try:                                   # the task's Sonnet slot (owner 12-13: fix with the model)
                    p = json.loads((OPS / "params.json").read_text(encoding="utf-8"))
                    p.setdefault("escalation", {})["grant_now"] = int(now)
                    p["version"] = int(p.get("version") or 0) + 1
                    p["updated_by"] = "feel_watch"
                    tmp = OPS / ".params.json.tmp"
                    tmp.write_text(json.dumps(p, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                    tmp.replace(OPS / "params.json")
                    with open(cfg["dir"] / "logs" / "params.jsonl", "a", encoding="utf-8") as f:
                        f.write(json.dumps({"path": "escalation.grant_now", "new": int(now), "role": "feel_watch", "ts": int(now),
                                            "why": f"owner 12-13 '클로드 모델로 계속 보완': Sonnet slot for task #{t.get('id')} ({k})"},
                                           ensure_ascii=False) + "\n")
                except Exception as e:  # noqa: BLE001
                    rep["grant_error"] = str(e)
    S.write_json_atomic(cfg["state_dir"] / "feel_watch.json", rep)
    with open(cfg["dir"] / "logs" / "feel_watch.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({k: rep[k] for k in ("at", "feelings", "bad", "bad_share", "kinds", "task")}, ensure_ascii=False) + "\n")
    return rep


if __name__ == "__main__":
    r = run(S.config(), act="--act" in sys.argv)
    print(json.dumps({k: r[k] for k in ("feelings", "bad", "bad_share", "kinds", "task")}, ensure_ascii=False))
    for k, v in r["examples"].items():
        for e in v[:2]:
            print(f"  [{k}] {e['word']} | {e['said'][:60]} -> {e['reply'][:80]}")

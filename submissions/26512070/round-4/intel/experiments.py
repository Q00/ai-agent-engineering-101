"""Experiment log (operator side, every 15 min). Notices what changed (card text, goal, AGENTS.md, kit, schedule,
tool versions) and records each change in agent/ops/experiments.jsonl; then compares the 6 hours before and after
each change (customer messages, distinct customers, sales, revenue) in ops/EXPERIMENTS.md.

    python -I -X utf8 experiments.py                 # detect changes, refresh the table
    python -I -X utf8 experiments.py --note "..."    # record a change by hand (an operator decision)
"""
import argparse, hashlib, json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ops_common import AGENT, OPS, RUN, our_sales, read_json, talks, hm

WINDOW = 6 * 3600
LOG = OPS / "experiments.jsonl"
STATE = OPS / "exp_state.json"


def h(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def snapshot():
    snap = {}
    card = read_json(AGENT / "card.json", {}) or {}
    desc = str(card.get("description", ""))
    snap["card"] = (h(desc), desc.splitlines()[0][:160] if desc else "")
    goal = str((read_json(AGENT / "agent.json", {}) or {}).get("goal", ""))
    snap["goal"] = (h(goal), f"{len(goal)}자")
    for name, p in (("AGENTS.md", AGENT / "AGENTS.md"), ("kit", RUN / "kit" / "agent_kit.py"), ("schedule", AGENT / "schedule.json")):
        t = p.read_text(encoding="utf-8") if p.exists() else ""
        snap[name] = (h(t), t[:160].replace("\n", " ") if name == "schedule" else "")
    for d in (AGENT / "tools").iterdir():
        if d.is_dir() and not d.name.startswith("."):
            rec = read_json(d / "forge.json", {}) or {}
            snap[f"tool:{d.name}"] = (str(rec.get("version")), f"v{rec.get('version')}")
    return snap


def record(kind, what, detail, ts=None):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": int(ts or time.time()), "kind": kind, "what": what, "detail": detail}, ensure_ascii=False) + "\n")


def metrics(t0, t1, sales, msgs):
    m = [x for x in msgs if t0 <= x["ts"] < t1]
    s = [x for x in sales if t0 <= x["ts"] < t1]
    return {"msgs": len(m), "customers": len({x.get("from") for x in m}), "sales": len(s),
            "revenue": sum(x.get("amount") or 0 for x in s)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--note")
    a = ap.parse_args()
    now = time.time()
    if a.note:
        record("operator", "note", a.note)
    old = read_json(STATE)
    new = snapshot()
    if old is None:
        record("baseline", "start", "실험 기록 시작(현재 상태를 기준으로 삼음)")
    else:
        for k, (hv, label) in new.items():
            if k not in old:
                record("tool" if k.startswith("tool:") else "change", k, f"새로 생김 {label}")
            elif old[k][0] != hv:
                record("tool" if k.startswith("tool:") else "change", k, f"{old[k][1]} → {label}".strip(" →"))
        for k in old:
            if k not in new:
                record("change", k, "사라짐")
    STATE.write_text(json.dumps(new, ensure_ascii=False), encoding="utf-8")

    events = [json.loads(l) for l in LOG.read_text(encoding="utf-8").splitlines() if l.strip()] if LOG.exists() else []
    first = min((e["ts"] for e in events), default=now) - WINDOW
    sales, msgs = our_sales(first), talks(first)
    rows = ["# 실험 기록 (운영자 스크립트, 15분마다). 바뀐 것마다 앞뒤 6시간 비교: 손님 메시지 / 손님 수 / 판매 / 매출",
            "| 시각 | 무엇 | 내용 | 앞 6h | 뒤 6h |", "|---|---|---|---|---|"]
    for e in events[-40:][::-1]:
        b = metrics(e["ts"] - WINDOW, e["ts"], sales, msgs)
        after_end = min(now, e["ts"] + WINDOW)
        a_ = metrics(e["ts"], after_end, sales, msgs)
        partial = "" if now >= e["ts"] + WINDOW else f" (진행 {int((now - e['ts']) / 3600)}h)"
        fmt = lambda m: f"{m['msgs']}/{m['customers']}/{m['sales']}/{m['revenue']}"
        rows.append(f"| {hm(e['ts'])} | {e['what']} | {str(e['detail'])[:70]} | {fmt(b)} | {fmt(a_)}{partial} |")
    (OPS / "EXPERIMENTS.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print("\n".join(rows[:12]))


if __name__ == "__main__":
    main()

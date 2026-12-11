#!/usr/bin/env python3
"""HQ 실행기: carry out what the consultant proposed, and judge it. Code only, in the 20-minute run, no model.

    python apply.py --dir <round-4 dir> [--dry]

Until 11-26 the loop stopped after the diagnosis: nobody carried a proposal out unless the owner typed it into a
session, and "was it done" was one line of chat. Now every proposal has a kind and this script takes it from there:

  lever    a number in hq/levers.json, inside the range the owner set there. Applied here, one step, one lever at a
           time; after 3 hours the proposal's own check decides: pass -> kept, stop line or still unclear at 6 hours
           -> the old value comes back. The same lever is not touched again for 6 hours.
  tool     the branch manager's work (forge_tool). Done is not a chat line: it is a passed line in logs/forge.jsonl
           after the proposal, or the tool installed by hq/promote.py. Not done in 2 hours -> to_hq: the HQ session's hourly
           loop sees it on its board (improve_brief, "도구 제안") and makes the cand_ itself (diagnosis 12-01: the manager had
           not forged since 11-30 15:10 and proposals ended 'not_done' after 6 hours).
  policy   policy.json is the owner's. Waits for the owner in the mini app; nothing is applied here.
  hq_code  a change to HQ scripts. Never automatic: one line in hq/hq_todo.jsonl for the owner's session.

hq/changes.jsonl is append-only: one line per event, {ts, id, event, ...}. app/loop.json is the mini app's view.
"""
import argparse, json, time
from pathlib import Path

HOLD, JUDGE_AFTER, GIVE_UP = 6 * 3600, 3 * 3600, 6 * 3600
TO_HQ = 2 * 3600


def tool_done(pid, s, forged, applied):
    """A forge of that tool by the manager, or an install by promote.py whose --what names this proposal's id (09:29: an
    unrelated replyform install closed a replyform proposal by its tool name alone)."""
    t = (s.get("tool") or "").removeprefix("cand_")
    hit = [f"{f['tool']}@v{f.get('version')}" for f in forged if f.get("ts", 0) > s["made"] and (not t or f.get("tool") in (t, "cand_" + t))]
    hit += [f"{a['tool']}@v{a.get('version')} (promote {pid})" for a in applied if a.get("ts", 0) > s["made"] and pid in str(a.get("what"))]
    return hit[-1] if hit else None


assert tool_done("9-0", {"tool": "cand_replyform", "made": 10}, [], [{"tool": "replyform", "version": 22, "ts": 20, "what": "5번 식품 보증"}]) is None
assert tool_done("9-0", {"tool": "cand_replyform", "made": 10}, [], [{"tool": "replyform", "version": 23, "ts": 20, "what": "도구 제안 9-0: 같은 쓰임"}]) == "replyform@v23 (promote 9-0)"
assert tool_done("9-0", {"tool": "cand_replyform", "made": 10}, [{"tool": "cand_replyform", "version": 1, "ts": 5}], []) is None


def jl(p):
    out = []
    try:
        for line in Path(p).read_text(encoding="utf-8").splitlines():
            try: out.append(json.loads(line))
            except ValueError: pass
    except OSError:
        pass
    return out


def judge(ck, h6):
    """keep / revert / unclear from the one six-hour number the proposal named."""
    v = (h6 or {}).get((ck or {}).get("metric"))
    if v is None: return "unclear", None
    up = ck["op"] == ">="
    if (v >= ck["pass_value"]) if up else (v <= ck["pass_value"]): return "keep", v
    if (v <= ck["stop_value"]) if up else (v >= ck["stop_value"]): return "revert", v
    return "unclear", v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    root, now = Path(a.dir), time.time()
    lev_p, ch_p = root / "hq" / "levers.json", root / "hq" / "changes.jsonl"
    levers = json.loads(lev_p.read_text(encoding="utf-8"))
    events = jl(ch_p)
    state = {}
    for e in events:
        if e.get("id"): state.setdefault(e["id"], {}).update(e)   # lines without id are notes, not proposals
    metrics = jl(root / "hq" / "metrics.jsonl")[-1:]
    h6 = metrics[0].get("h6") if metrics else {}
    # 12-03 20:3x: a reinstall by lifeline (or an HQ install) raises the version but is not the manager's work; it closed two
    # proposals as executed (1796270442-0, 1796248845-0). Only the manager's own forges count here.
    forged = [f for f in jl(root / "logs" / "forge.jsonl") if f.get("passed") and not str(f.get("by") or "").startswith(("lifeline", "HQ"))]
    applied = [r for r in jl(root / "hq" / "apply_log.jsonl") if r.get("event") == "applied"]
    new = []

    def emit(pid, event, **kw):
        e = {"ts": int(now), "at": time.strftime("%m-%d %H:%M", time.gmtime(now + 9 * 3600)), "id": pid, "event": event, **kw}
        new.append(e)
        state.setdefault(pid, {}).update(e)

    # 1. new proposals
    for c in jl(root / "hq" / "consults.jsonl")[-12:]:
        if not c.get("sent") or now - c["ts"] > GIVE_UP: continue
        for i, pr in enumerate((c.get("answer") or {}).get("proposals") or []):
            pid, kind = f"{c['ts']}-{i}", pr.get("kind")
            if pid in state or not kind: continue
            base = {"kind": kind, "made": c["ts"], "what": pr.get("proposal", "")[:160], "check": pr.get("check")}
            if kind == "lever":
                name, L = pr.get("lever"), levers.get(pr.get("lever"))
                to = pr.get("to")
                why = None
                if not L: why = "no such lever"
                elif L.get("inactive"): why = "inactive: nothing reads this lever in focus mode"
                elif not isinstance(to, (int, float)) or to == L["value"]: why = "no new value"
                elif not L["min"] <= to <= L["max"]: why = f"outside the owner's range {L['min']}..{L['max']}"
                elif abs(to - L["value"]) > L["step"]: why = f"more than one step ({L['step']}) from {L['value']}"
                elif any(s.get("event") == "applied" for s in state.values()): why = "another lever change is still being measured"
                elif any(e.get("lever") == name and e.get("event") in ("applied", "reverted") and now - e["ts"] < HOLD for e in events + new): why = "this lever was touched in the last 6 hours"
                if why:
                    emit(pid, "rejected", **base, lever=name, to=to, why=why)
                else:
                    emit(pid, "applied", **base, lever=name, **{"from": L["value"]}, to=to, cash_then=(h6 or {}).get("cash_net_6h"))
                    L["value"] = int(to) if float(to).is_integer() else to
            elif kind == "tool":
                emit(pid, "open_tool", **base, tool=pr.get("tool") or "")
            elif kind == "candidate":                     # a serving tool: the manager forges cand_<tool>, hq/promote.py tests it
                emit(pid, "open_tool", **base, tool="cand_" + (pr.get("tool") or ""))
            elif kind == "policy":
                emit(pid, "waiting_owner", **base)
            else:
                emit(pid, "todo", **base)
                if not a.dry:
                    with (root / "hq" / "hq_todo.jsonl").open("a", encoding="utf-8") as f:
                        f.write(json.dumps({"ts": int(now), "id": pid, "what": pr.get("proposal"), "problem": pr.get("problem"),
                                            "evidence": pr.get("evidence"), "done": False}, ensure_ascii=False) + "\n")

    # 12-02: the owner's decision on a proposal (hq/proposal_decisions.json {id: {"event": "rejected", "why": ...}}) closes it once
    try: decided = json.loads((root / "hq" / "proposal_decisions.json").read_text(encoding="utf-8"))
    except (OSError, ValueError): decided = {}
    for pid, dcs in decided.items():
        ev_d = str(dcs.get("event") or "rejected")
        if pid in state and state[pid].get("event") != ev_d and (state[pid].get("event") in ("open_tool", "to_hq") or dcs.get("correct")):
            emit(pid, ev_d, why=str(dcs.get("why") or "")[:200])   # correct: true also fixes a wrong close (12-02 #1796174437-0)

    # 2. judge what is open
    for pid, s in list(state.items()):
        ev, age = s.get("event"), now - s.get("made", now)
        if ev in ("open_tool", "to_hq") and pid in decided: continue   # the owner's decision stands; no closing by tool name
        if ev in ("open_tool", "to_hq"):
            by = tool_done(pid, s, forged, applied)
            if by: emit(pid, "executed", by=by)
            elif ev == "open_tool" and age > TO_HQ:              # the manager did not: the HQ session's hourly loop takes it
                emit(pid, "to_hq", why="no forge in 2 hours: on the HQ board as 도구 제안")
        if ev == "executed" and str(s.get("by", "")).endswith("(promote)"):   # closed by the tool name alone (09:29): open again
            emit(pid, "to_hq", why="reopened: an unrelated install of the same tool had closed it")
        ev = state[pid].get("event")
        if ev in ("applied", "executed") and age >= JUDGE_AFTER:
            verdict, v = judge(s.get("check"), h6)
            # 11-27 (diagnosis 13-4): three hours here is about ten sales, which is chance. A lever is kept or put back only
            # after six hours and 20 sales in them; its stop line still acts at once, and at twelve hours it is judged anyway.
            thin = ev == "applied" and verdict != "revert" and (age < 6 * 3600 or ((h6 or {}).get("sales") or 0) < 20)
            if (thin and age < 12 * 3600) or (verdict == "unclear" and age < GIVE_UP): continue
            cash_now, cash_then = (h6 or {}).get("cash_net_6h"), s.get("cash_then")
            if ev == "applied" and verdict == "keep" and None not in (cash_now, cash_then) and cash_now < cash_then:
                verdict = "revert"                               # it met its own line by spending: six-hour cash fell
                s["why_cash"] = f"cash_net_6h {cash_then} -> {cash_now}"
            if ev == "applied" and verdict != "keep":            # stop line, or six hours without an answer: the old value
                levers[s["lever"]]["value"] = s["from"]
                emit(pid, "reverted", lever=s["lever"], to=s["from"], verdict=verdict, now_value=v, why=s.get("why_cash"))
            else:
                emit(pid, {"keep": "kept", "revert": "failed", "unclear": "unclear"}[verdict], now_value=v)
        if ev == "waiting_owner" and age > 24 * 3600:
            emit(pid, "expired", why="no owner answer in 24 hours")

    # The branch manager sees only the last 3,000 characters of notes.md. Its own notes pushed the routine 15,000 characters
    # back and it stopped posting for nine hours (11-26 19:01 on). So code puts the routine back in view when it slides out.
    try:
        notes, rules = root / "notes.md", (root / "hq" / "note_rules.md").read_text(encoding="utf-8")
        if not a.dry and "운영 규칙 (본사, 최신)" not in notes.read_text(encoding="utf-8")[-2200:]:
            with notes.open("a", encoding="utf-8") as f: f.write(rules)
            print("[apply] routine put back at the end of notes.md")
    except OSError:
        pass
    closed = [s for s in state.values() if s.get("event") in ("kept", "reverted", "failed", "unclear", "not_done")]
    todo = [t for t in jl(root / "hq" / "hq_todo.jsonl") if not t.get("done") and not t.get("hold")]
    try: proj = json.loads((root / "data" / "buy_plan.json").read_text(encoding="utf-8")).get("projection")
    except (OSError, ValueError): proj = None
    said = [{"at": time.strftime("%m-%d %H:%M", time.gmtime(x["ts"] + 9 * 3600)), "text": str(x.get("said_first"))[:220]}
            for x in jl(root / "logs" / "app.jsonl")[-40:] if x.get("said_first") and not x.get("page_open") and now - x.get("ts", 0) < 12 * 3600][-6:]
    view = {"at": time.strftime("%m-%d %H:%M", time.gmtime(now + 9 * 3600)), "projection": proj, "manager_said": said,   # what it told an empty room
            "cash_round": (h6 or {}).get("cash_net_round"),
            "levers": {k: {x: v[x] for x in ("value", "min", "max", "step", "what")} for k, v in levers.items()},
            "open": [{k: s.get(k) for k in ("id", "at", "event", "kind", "lever", "from", "to", "tool", "what", "check")} for s in state.values()
                     if s.get("event") in ("applied", "open_tool", "to_hq", "executed", "waiting_owner")],
            "recent": [{k: s.get(k) for k in ("id", "at", "event", "kind", "lever", "to", "by", "why", "what", "now_value")} for s in sorted(state.values(), key=lambda s: -s["ts"])[:8]],
            "verdicts": {k: sum(1 for s in closed if s["event"] == k) for k in ("kept", "reverted", "failed", "unclear", "not_done")},
            "hq_todo": [{"id": t["id"], "what": (t.get("what") or "")[:200]} for t in todo[-6:]]}
    print(f"[apply] {view['at']} new events: {[(e['event'], e.get('lever') or e.get('tool') or e.get('kind')) for e in new]} "
          f"levers: { {k: v['value'] for k, v in levers.items()} } verdicts: {view['verdicts']} todo: {len(todo)}")
    if a.dry:
        return
    if new:
        with ch_p.open("a", encoding="utf-8") as f:
            for e in new: f.write(json.dumps(e, ensure_ascii=False) + "\n")
        lev_p.write_text(json.dumps(levers, ensure_ascii=False, indent=1), encoding="utf-8")
    (root / "app" / "loop.json").write_text(json.dumps(view, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Which model the shop agent thinks with, decided by events, not by money.

    python ops/escalate.py status                 the current level, why, and until when
    python ops/escalate.py up "<reason>" [--minutes 30]   call the heavy model now (ops/tell.py does this too)
    python ops/escalate.py down                   back to the routine model now

Routine work (pulse, restock, forum, sleep) runs on ROUTINE (Sonnet 5.5). The heavy model (Opus 5.5) is called when
something needs judgement or engineering, and stays for HOLD minutes after the last such event:
  - our shop answered a test question badly (watch.py probe)
  - a tool failed its test or failed when called (logs/forge.jsonl, tools/index.json)
  - a customer complaint or a payment problem reached the agent (the handler deferred it)
  - an instruction from the owner, the analyst, the strategist or the watcher (ops/tell.py, brain.py, watch.py)
  - the wallet does not match the ledger, sales stalled, the strategist woke on an event
watch.py calls check() every minute; the others call up(). The proxy (ops/llm_proxy.py) re-reads ops/llm.json when it
changes, so the next model call already uses the new model. Every change is logged in logs/model.jsonl. The money caps
in llm.json stay only as a guard against a runaway loop; they do not choose the model.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

OPS = Path(__file__).resolve().parent
R4 = OPS.parent
LLM = OPS / "llm.json"
ROUTINE = "claude-sonnet-5-5"
HEAVY = "claude-opus-5-5"
FALLBACK = {HEAVY: ROUTINE, ROUTINE: "claude-haiku-5-5"}
HOLD = 30                                            # minutes the heavy model stays after the last event


def state_path():
    sys.path.insert(0, str(OPS))
    import status as S
    return S.config()["state_dir"] / "escalation.json"


def read(path=None):
    try:
        return json.loads((path or state_path()).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"level": "routine", "until": 0, "reasons": []}


def write(st, path=None):
    p = path or state_path()
    tmp = p.with_name("." + p.name + ".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


PLAYBOOK = R4 / "state" / "playbook.md"            # the director's working method (ops/brain.py write_playbook)
PLAYBOOK_OFF = R4 / "state" / "playbook.off"       # selfcheck writes it when the suffix brought refusals
ROUTINE_SCOPE = (
    "ROUTINE MODE (you run on the light model now; owner 11-26: the light model does not carry out big strategy). "
    "Do only: pulse, restock, sleep, and a one-line answer to an operator message. Do NOT forge or rebuild tools, read "
    "tool source, work on code tasks, change strategy, prices, targets or settings, post or reply on the forum, or "
    "answer customers by hand, even when a task or reminder asks you to: those wait for the heavy model's work slot. "
    "When something needs more than the routine (a tool fails, a task needs code, a number looks wrong, a customer "
    "problem reaches you), call app_say ONCE with one line that starts with \"[경고]\": what you saw, with the number, "
    "and go back to the routine. Never send the same warning twice in an hour. "
    "You decide when the heavy model is needed (owner 11-27): when an open task needs tool code (forge, reading tool "
    "source, a fix that must pass a test), call app_say ONCE with a line that starts with \"[Opus 요청] #<task id>\" and "
    "one short reason; the operator opens a 40-minute heavy slot when budget, time of day (not 02-08 KST) and a 60-minute "
    "gap allow. Do not ask for settings-only or one-line work: do that yourself or leave it. At most one request an hour.")
HEAVY_SCOPE = (
    "HEAVY MODE (you were raised to the heavy model for this reason: {reason}). Do that work now, keep selling while "
    "you build, test a tool before it replaces the old one, and report the result in one app_say line. Restock windows "
    "still come first, but between windows WORK ON THE OPEN TASKS: never sleep longer than 60 s while an owner task is "
    "open in this mode (owner 11-27 17:20: the agent slept 1,100 s and 570 s in a work slot and fixed nothing).")


# 11-26 21:05 KST: the playbook (written 10:43, not refreshed since) told the agent to STOP restocking for 1200 s when a
# window spent over window_budget, cash fell under 5,000,000 or the shelf fell under 250 units. It skipped windows at
# 19:31 and 20:05 for a 75k vs 70k overshoot while the shelf aged to 69% grade C and the 1 h share fell to 13%; with the
# owner's 600k stock plan the shelf rule would stop buying exactly when the shelf runs low. These lines come after the
# playbook on every call and replace what it says on these points.
OVERRIDES = (
    "OPERATOR OVERRIDES (owner 11-26 21:05 KST; they replace any playbook line that says otherwise): "
    "1) Call restock once in EVERY restock window. Never skip a window because a window spent over window_budget, "
    "cash is under 5,000,000, stock cost is over the ceiling or the shelf is low: the restock tool and the self-check "
    "keep the budget. If a window spent more than "
    "1.3x window_budget, send one [경고] line and still restock in the next window. "
    "2) A shelf under 250 units is a reason to restock the best sellers, never a reason to stop. "
    "3) Stop and leave it to the operator only when restock returns errors in two windows in a row. "
    "4) The depth targets are the ones in params (depth.targets, refreshed every 10 min by the operator's code); "
    "older numbers in the playbook are stale. 취나물 G159be1f8 may be bought up to its params target. "
    "5) Fresh units of the best sellers (eggs, 취나물, 둥굴레차, 총각김치) come first inside the budget. "
    "6) Call restock with no max_spend (restock {}): stock.fast_budget is the cap, and only that path shrinks a lot to "
    "fit; with max_spend a lot bigger than what is left is skipped whole (eggs got 0 units in 7 windows that way). "
    "7) pulse's waste6h, cost_1h, brake and target are known to be wrong (a torn line in state/offers.jsonl, and only "
    "about 2 h of sales counted): never use them to skip a window or to size buying.")


def suffix_for(model, reason=""):
    if PLAYBOOK_OFF.exists():
        return None
    try:
        body = PLAYBOOK.read_text(encoding="utf-8").strip()
    except OSError:
        body = ""
    scope = HEAVY_SCOPE.format(reason=(reason or "an event")[:200]) if model == HEAVY else ROUTINE_SCOPE
    return (body + "\n\n" + OVERRIDES + "\n\n" + scope).strip()


def refresh_suffix():
    """Rewrite the agent's system suffix for its current model (keeping the heavy mode's reason), e.g. after OVERRIDES
    changed. set_model() leaves the suffix alone while the model stays heavy."""
    cfg = json.loads(LLM.read_text(encoding="utf-8"))
    a = cfg["clients"]["agent"]
    m = re.search(r"for this reason: (.*?)\)\. Do that work", a.get("system_suffix") or "")
    suffix = suffix_for(a.get("model"), m.group(1) if m else "")
    if a.get("system_suffix") == suffix:
        return False
    a["system_suffix"] = suffix
    tmp = LLM.with_name(".llm.json.tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(LLM)
    return True


def set_model(model, reason):
    """Point the proxy's "agent" client at model (atomic write; the proxy picks it up on its next call), with the
    system suffix of that mode: the director's playbook plus what this model may do (11-26)."""
    cfg = json.loads(LLM.read_text(encoding="utf-8"))
    a = cfg["clients"]["agent"]
    suffix = suffix_for(model, reason)
    if a.get("model") == model and (model == HEAVY or a.get("system_suffix") == suffix):
        return False
    a["system_suffix"] = suffix
    if a.get("model") == model:                      # same model, new playbook: write the suffix only
        tmp = LLM.with_name(".llm.json.tmp")
        tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(LLM)
        return True
    old = a.get("model")
    a["model"] = model
    a["refusal_fallback"] = FALLBACK.get(model, ROUTINE)
    tmp = LLM.with_name(".llm.json.tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(LLM)
    with open(R4 / "logs" / "model.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": int(time.time()), "from": old, "to": model, "why": reason[:300]}, ensure_ascii=False) + "\n")
    return True


# 11-28 (owner away: "내가 없어도 잘 돌아갈지"): only events the heavy model can actually fix may call it by themselves,
# and only while the budget lasts to the close (ops/llm_pace.py). In 72 h the automatic switches were: probe failed 10,
# wallet/ledger mismatch 5, share fell 4, shelf low, strategist 2 - the agent can fix none of the last four by
# thinking harder, and each held Opus for 30 min ($3-6). Those stay alerts. source: "owner" (ops/tell.py, the owner
# in the app) always passes; "slot" (the tool-task work slot, guarded in watch.check_tasks) needs the budget pace;
# "auto" needs AUTO_ALLOW, the pace, at most params.escalation.auto.max_per_day a day and min_gap_min apart.
AUTO_ALLOW = re.compile(r"응대 도구 장애|시험 문의에 응대가 실패|도구 실행 실패|도구 테스트 3번 연속 실패")


def allowed(reason, source, st, now):
    """(ok, why not) for one call of the heavy model."""
    if source == "owner":
        return True, ""
    try:
        import llm_pace
        pace_ok = llm_pace.heavy_ok(now)
    except Exception:  # noqa: BLE001
        pace_ok = False
    if not pace_ok:
        return False, "budget pace (ops/llm_pace.py)"
    if source == "slot":
        return True, ""
    try:
        au = ((json.loads((OPS / "params.json").read_text(encoding="utf-8")) or {}).get("escalation") or {}).get("auto") or {}
    except (OSError, ValueError):
        au = {}
    if au.get("on") is False:
        return False, "params.escalation.auto.on is false"
    if not AUTO_ALLOW.search(reason or ""):
        return False, "not an event the heavy model can fix (alert only)"
    day0 = now - ((now + 9 * 3600) % 86400)
    autos = [t for t in (st.get("auto_ups") or []) if t >= day0]
    if len(autos) >= int(au.get("max_per_day", 2)):
        return False, f"{len(autos)} automatic slots today already"
    if autos and now - max(autos) < float(au.get("min_gap_min", 180)) * 60:
        return False, "the last automatic slot was under min_gap_min ago"
    return True, ""


def up(reason, minutes=HOLD, path=None, source="auto"):
    """An event that needs the heavy model: switch now (or keep it) and hold it for `minutes` from now.
    Returns the state; st["denied"] says why when the guard (allowed) kept the routine model."""
    st = read(path)
    now = time.time()
    ok, why_not = allowed(reason, source, st, now)
    if not ok:
        seen = st.setdefault("denied_seen", {})
        key = re.sub(r"[\d#:%/ ]+", "", reason or "")[:40]
        if now - seen.get(key, 0) >= 3600:              # one log line an hour per kind of event
            seen[key] = now
            for k in [k for k, t in seen.items() if now - t > 86400]:
                seen.pop(k)
            write(st, path)
            try:
                with open(R4 / "logs" / "model_denied.jsonl", "a", encoding="utf-8") as f:
                    f.write(json.dumps({"ts": int(now), "denied": reason[:200], "why": why_not, "source": source},
                                       ensure_ascii=False) + "\n")
            except OSError:
                pass
        st["denied"] = why_not
        return st
    if source == "auto":
        st["auto_ups"] = ([t for t in (st.get("auto_ups") or []) if t >= now - 2 * 86400] + [now])[-20:]
    st["until"] = max(st.get("until", 0), now + minutes * 60)
    st["reasons"] = ([{"ts": int(now), "why": reason[:200]}] + list(st.get("reasons") or []))[:12]
    if st.get("level") != "heavy":
        st["level"], st["since"] = "heavy", int(now)
    write(st, path)
    set_model(HEAVY, reason)
    return st


def down(reason="no event for a while", path=None):
    st = read(path)
    st.update(level="routine", until=0, since=int(time.time()))
    write(st, path)
    set_model(ROUTINE, reason)
    return st


def check(path=None):
    """Called every minute by watch.py after it has gathered this round's events through up(): back to the routine
    model once the hold has run out."""
    st = read(path)
    if st.get("level") == "heavy" and time.time() >= st.get("until", 0):
        return down(path=path)
    if st.get("level") != "heavy":                   # keep llm.json in line with the state (a hand edit, a restart)
        set_model(ROUTINE, "routine level")
    return st


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["status", "up", "down"])
    ap.add_argument("reason", nargs="?", default="by hand")
    ap.add_argument("--minutes", type=float, default=HOLD)
    a = ap.parse_args()
    if a.cmd == "up":
        st = up(a.reason, a.minutes, source="owner")       # by hand = the owner's call
    elif a.cmd == "down":
        st = down(a.reason)
    else:
        st = read()
    left = max(0, int((st.get("until", 0) - time.time()) / 60))
    model = json.loads(LLM.read_text(encoding="utf-8"))["clients"]["agent"]["model"]
    print(f"level {st.get('level')} · model {model}" + (f" · {left}분 더" if st.get("level") == "heavy" else ""))
    for r in (st.get("reasons") or [])[:5]:
        print(f"  {time.strftime('%m-%d %H:%M', time.localtime(r['ts']))} {r['why']}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Which model the shop agent thinks with, decided by events, not by money.

    python ops/escalate.py status                 the current level, why, and until when
    python ops/escalate.py up "<reason>" [--minutes 30]   call the heavy model now (ops/tell.py does this too)
    python ops/escalate.py down                   back to the routine model now

Routine work (pulse, restock, forum, sleep) runs on ROUTINE; the heavy model is called when something needs judgement or
engineering, and stays for HOLD minutes after the last such event. Which models: params.escalation.routine_model and
heavy_model (12-05: Haiku 5.5 and Sonnet 5.5, the round's budget was nearly spent; before that Sonnet 5.5 and Opus 5.5).
Events:
  - our shop answered a test question badly (watch.py probe)
  - a tool failed its test or failed when called (logs/forge.jsonl, tools/index.json)
  - a customer complaint or a payment problem reached the agent (the handler deferred it)
  - an instruction from the owner, the analyst, the strategist or the watcher (ops/tell.py, brain.py, watch.py)
  - the wallet does not match the ledger, sales stalled, the strategist woke on an event
watch.py calls check() every minute; the others call up(). The proxy (ops/llm_proxy.py) re-reads ops/llm.json when it
changes, so the next model call already uses the new model. Every change is logged in logs/model.jsonl. The money caps
in llm.json stay as the backstop; since 11-28 every automatic switch also passes allowed() below (only events the
heavy model can fix, inside the budget pace of ops/llm_pace.py).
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
ROUTINE = "claude-sonnet-5-5"                         # defaults; params.escalation.routine_model / heavy_model replace
HEAVY = "claude-opus-5-5"                            # them on every call (models() below, 12-05)
FALLBACK = {HEAVY: ROUTINE, ROUTINE: "claude-haiku-5-5"}
HOLD = 30                                            # minutes the heavy model stays after the last event


def _esc():
    try:
        return (json.loads((OPS / "params.json").read_text(encoding="utf-8")) or {}).get("escalation") or {}
    except (OSError, ValueError):
        return {}


def models():
    """Set ROUTINE / HEAVY / FALLBACK from params.escalation {routine_model, heavy_model} and return (routine, heavy).
    12-05 18:50 KST: $467.50 of the round's $500 was spent with 10 days left (12-02..12-04 cost $51-68 a day on Sonnet;
    78% of a quiet hour is re-writing the 31k-token context at every wake, because the kit puts the clock in its second
    line so nothing after it caches). The routine loop on Haiku 5.5 costs about $1 a day; work slots (an owner tell, a
    broken handler, tool tasks inside the pace of ops/llm_pace.py) run on Sonnet 5.5. Read on every call, so a change
    in params needs no restart."""
    global ROUTINE, HEAVY, FALLBACK
    e = _esc()
    r, h = str(e.get("routine_model") or "claude-sonnet-5-5"), str(e.get("heavy_model") or "claude-opus-5-5")
    if r == h:                                       # one model for both levels would hide the level: keep the defaults
        r, h = "claude-sonnet-5-5", "claude-opus-5-5"
    ROUTINE, HEAVY = r, h
    FALLBACK = {h: r, r: h if "haiku" in r else "claude-haiku-5-5"}
    return r, h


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
    "MODE NOW: ROUTINE + FIXER (light model; owner 11-28 11:10: the heavy model is off, you handle problems yourself and "
    "report how in the app). Every cycle: pulse, restock {} once per window, sleep. When something is broken (a tool "
    "errors, a customer got a wrong or empty answer, a test task is open, restock errors twice, an owner order), fix it "
    "yourself under section 4: smallest change, one tool per change, the new version replaces the old one only after "
    "its test passes, then check one real question; if it fails, put the previous version back unchanged. Restock "
    "windows come first. Then report once in app_say, Korean, plain words: \"[조치 보고] 문제: <what, with the number> / "
    "원인: <cause> / 조치: <what you changed, tool and version> / 확인: <test result>\". If you could not fix it, the "
    "same line with \"조치: 못 함 - <why>\" and keep the routine. Section 3 (never-do list) still holds.")
# 12-05: with params.escalation.heavy_off false the routine model does the routine only (it is the cheap one, Haiku 5.5
# since 12-05) and tool work waits for a work slot on the heavy model; ROUTINE_SCOPE above stays for heavy_off true.
LIGHT_SCOPE = (
    "MODE NOW: ROUTINE (light model; operator 12-05: the round's model budget is nearly spent, so this mode only keeps "
    "the shop running). The cycle: (1) the operator's bell message (\"재입고 창이 곧 열립니다\") comes about 8 s before "
    "each restock window: call restock {} at once, one time, and let it run to the end; (2) then pulse and clear_rate; "
    "(3) then sleep 1080 s. Do not work out opening times yourself and never sleep longer than 1100 s: the bell wakes "
    "you (this replaces the sleep rule of the guideline). If you wake without a bell, pulse, and call restock {} only "
    "when pulse shows the window open. In this mode do NOT forge, patch, roll back or re-test any tool and do not start task work, even "
    "when a task, a test failure, a reminder or an alert asks for it: answer it in one line (\"작업 시간에 처리\") and "
    "keep the routine; the operator opens a work slot on a stronger model for tool work. Only when customers get no "
    "answer at all or restock errors twice in a row, say so once in app_say (\"[경고] <what, with the number>\") and "
    "keep the routine. Section 3 (never-do list) still holds.")
HEAVY_SCOPE = (
    "MODE NOW: WORK SLOT (heavy model, raised for: {reason}). Section 4 of the guideline applies: do that work now, "
    "only the tasks named, keep selling while you build, test before a tool replaces the old one, report each result in "
    "one app_say line. Restock windows still come first (restock {{}} once per window). Between windows work on the "
    "named tasks and do not sleep longer than 30 s while one is open; if a task text is not in your context, read it from the latest operator message (app history) instead of dropping it (owner 11-28 05:30 '속도가 생명': the agent slept 660 s in a slot after losing task 2) (owner 11-27 17:20: the agent slept 1,100 s in a "
    "slot and fixed nothing). When they are done or put on hold, return to the routine; sections 2, 3, 5-7 still hold.")


# 11-26 21:05 KST: the playbook (written 10:43, not refreshed since) told the agent to STOP restocking for 1200 s when a
# window spent over window_budget, cash fell under 5,000,000 or the shelf fell under 250 units. It skipped windows at
# 19:31 and 20:05 for a 75k vs 70k overshoot while the shelf aged to 69% grade C and the 1 h share fell to 13%; with the
# owner's 600k stock plan the shelf rule would stop buying exactly when the shelf runs low. These lines come after the
# playbook on every call and replace what it says on these points.
# 11-28 01:10 KST (owner away; "sonnet 모델이여도 문제 없도록"): the guideline itself is state/playbook.md now, written
# by the operator for the unattended run. The old lines 4-5 named 11-26 best sellers (eggs, 취나물, 둥굴레차, 총각김치)
# as "first": stale since the 11-27 review (profit is rice and tissue; perishables replace their own sales only).
OVERRIDES = (
    "PRECEDENCE (operator 11-28): this guideline replaces any older playbook, note, task text or reminder that "
    "disagrees. Call restock {} once in every window: never skip a window because a window spent over window_budget, "
    "cash looks low, stock cost is over the ceiling or the shelf is low; the tool and the operator's code keep the "
    "budget. What to buy is depth.targets in params (refreshed every 10 minutes); item lists in older notes are stale.")


def suffix_for(model, reason=""):
    if PLAYBOOK_OFF.exists():
        return None
    try:
        body = PLAYBOOK.read_text(encoding="utf-8").strip()
    except OSError:
        body = ""
    models()
    if model == HEAVY:
        scope = HEAVY_SCOPE.format(reason=(reason or "an event")[:200])
    else:
        scope = ROUTINE_SCOPE if _esc().get("heavy_off") else LIGHT_SCOPE
    return (body + "\n\n" + OVERRIDES + "\n\n" + scope).strip()


def refresh_suffix():
    """Rewrite the agent's system suffix for its current model (keeping the heavy mode's reason), e.g. after OVERRIDES
    changed. set_model() leaves the suffix alone while the model stays heavy."""
    cfg = json.loads(LLM.read_text(encoding="utf-8"))
    a = cfg["clients"]["agent"]
    m = re.search(r"(?:raised for|for this reason): (.*?)\)\. (?:Section 4|Do that work)", a.get("system_suffix") or "")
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
    models()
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
EMERGENCY = re.compile(r"응대 도구 장애|시험 문의에 응대가 실패")
AUTO_ALLOW = re.compile(r"응대 도구 장애|시험 문의에 응대가 실패|도구 실행 실패|도구 테스트 3번 연속 실패")


def allowed(reason, source, st, now):
    """(ok, why not) for one call of the heavy model."""
    try:   # 11-28 11:10 owner "opus 끄고 문제가 발생하면 sonnet이 대응하고 … 어플리케이션으로 보고": no heavy model at all
        if (((json.loads((OPS / "params.json").read_text(encoding="utf-8")) or {}).get("escalation") or {}).get("heavy_off")):
            return False, "params.escalation.heavy_off (owner: Sonnet handles problems itself)"
    except (OSError, ValueError):
        pass
    if source == "owner":
        return True, ""
    try:
        import llm_pace
        pace_ok = llm_pace.heavy_ok(now)
    except Exception:  # noqa: BLE001
        pace_ok = False
    # a handler that does not answer customers stops every sale: it may call the heavy model even over the budget
    # pace (still at most max_per_day a day and min_gap_min apart; the proxy's daily cap downgrades beyond that)
    emergency = source == "auto" and bool(EMERGENCY.search(reason or ""))
    if not pace_ok and not emergency:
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
    models()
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
    models()
    st = read(path)
    st.update(level="routine", until=0, since=int(time.time()))
    write(st, path)
    set_model(ROUTINE, reason)
    return st


def check(path=None):
    """Called every minute by watch.py after it has gathered this round's events through up(): back to the routine
    model once the hold has run out."""
    models()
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

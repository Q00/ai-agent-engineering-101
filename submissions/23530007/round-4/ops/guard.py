#!/usr/bin/env python3
"""Safety lines for every action on the shop's numbers (user 11-25 20:40: one wrong choice dropped the rank; that is
fatal, there must be a safety line).

    .venv/bin/python ops/guard.py          print the guard's state (trials, freeze)

On 11-25 three single changes each cost the lead before anyone undid them: fresh prices raised at 13:18/13:50 (share
50% -> 35% within the hour), forum_minutes 5 -> 15 at 14:52 (3 posts an hour against the rival's 9), the fast-line
budget raised at 18:06 while cash fell. The lines, all in code:

BEFORE a change (brain.apply_params calls allow() for every role):
  - FREEZE: while the circuit breaker is on, roles may only put numbers back (toward the value of 2 h ago), nothing new
  - RATE: at most MAX_PER_HOUR changes by the roles in any hour, and one change per path per PATH_GAP
  - DAILY DRIFT: a price multiplier may move at most PRICE_DAY in 24 h in total; a stock or shelf number at most a
    third of its value
AFTER a change (watch.py check_guard every 10 min, trials()):
  - every role change is a TRIAL for TRIAL_S; if our share of deals in the hour after is down by TRIAL_DROP or more
    against the hour before (with at least 30 market deals in each), and the number still holds the new value, it is put
    back, logged with the figures, and the reviewer note says why
THE CIRCUIT BREAKER (check_guard):
  - our 1-hour share under BREAK_SHARE x our 24-hour share, or our 1-hour deals under half of the top rival's, for two
    checks in a row: freeze new changes for FREEZE_S, put back every role change of the last 2 hours that is still in
    place, alert the person, wake the auditor and the investigator
Changes by "selfcheck"/"guard" reverts are always allowed (they restore). The person (role "operator" by hand) is not
limited, only logged.
"""
import json
import sys
import time
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import status as S  # noqa: E402

MAX_PER_HOUR = 4
PATH_GAP = 2 * 3600
PRICE_DAY = 0.08
TRIAL_S = 3600
TRIAL_DROP = 0.08
BREAK_SHARE = 0.6
FREEZE_S = 3600
LIMITED_ROLES = ("auditor", "strategist", "reviewer", "investigator", "analyst")


def state(cfg):
    return S.read_json(cfg["state_dir"] / "guard.json", {}) or {}


def save(cfg, st):
    S.write_json_atomic(cfg["state_dir"] / "guard.json", st)


def log_rows(cfg, hours=26):
    now = time.time()
    try:
        rows = [json.loads(x) for x in (cfg["dir"] / "logs" / "params.jsonl").read_text(encoding="utf-8").splitlines()[-1500:] if x.strip()]
    except (OSError, ValueError):
        return []
    return [r for r in rows if (r.get("ts") or 0) >= now - hours * 3600]


def allow(cfg, role, path, old, new, now=None):
    """None if the change may go ahead, else the reason it may not (Korean)."""
    if role not in LIMITED_ROLES or not isinstance(old, (int, float)) or not isinstance(new, (int, float)):
        return None
    now = now or time.time()
    st = state(cfg)
    rows = [r for r in log_rows(cfg) if r.get("role") in LIMITED_ROLES]
    if st.get("freeze_until", 0) > now:
        before = next((r.get("old") for r in rows if r.get("path") == path and (r.get("ts") or 0) >= now - 2 * 3600), None)
        if before is None or abs(new - before) > abs(old - before):
            return f"안전선: 회로 차단 중({(st['freeze_until'] - now) / 60:.0f}분 남음), 되돌리는 변경만 가능"
    if sum(1 for r in rows if (r.get("ts") or 0) >= now - 3600) >= MAX_PER_HOUR:
        return f"안전선: 역할 변경은 1시간에 {MAX_PER_HOUR}개까지"
    last = max([r.get("ts") or 0 for r in rows if r.get("path") == path] or [0])
    if now - last < PATH_GAP:
        return f"안전선: {path}는 {PATH_GAP // 3600}시간 안에 한 번만 (마지막 변경 {(now - last) / 60:.0f}분 전)"
    if path.startswith("price.") and "hours" not in path and "match" not in path:
        moved = sum(abs((r.get("new") or 0) - (r.get("old") or 0)) for r in log_rows(cfg, 24)
                    if r.get("path") == path and isinstance(r.get("new"), (int, float)) and isinstance(r.get("old"), (int, float)))
        if moved + abs(new - old) > PRICE_DAY + 1e-9:
            return f"안전선: {path}는 24시간에 합계 {PRICE_DAY}까지만 움직임 (이미 {moved:.2f})"
    if path.startswith(("stock.", "shelf.")) and old and abs(new - old) > abs(old) / 3:
        return f"안전선: {path}는 한 번에 3분의 1 넘게 바꾸지 않음"
    return None


def _share(settles, me, a, b):
    from collections import Counter
    n = Counter(w for ts, w, d in settles if a <= ts < b)
    t = sum(n.values())
    return (n[me] / t if t else None), t, n


def _hurts(cfg, path, cur, back):
    """True if putting `path` back from `cur` to `back` would worsen a goal that is missed now (ops/selfcheck.py HARMS)."""
    try:
        import selfcheck
        missed = {i["key"] for i in (S.read_json(cfg["state_dir"] / "scorecard.json", {}) or {}).get("items", []) if not i.get("ok")}
        up = back > cur
        return any(g in missed and any(path == x or path.startswith(x + ".") for x in paths) and bad_up == up
                   for g, (paths, bad_up) in selfcheck.HARMS.items())
    except Exception:  # noqa: BLE001
        return False


def trials(cfg, ctx, now=None):
    """Judge the role changes whose trial hour has passed; put back the ones followed by a share drop."""
    import brain
    now = now or time.time()
    st = state(cfg)
    judged = set(st.get("judged") or [])
    params = S.read_json(OPS / "params.json", {}) or {}
    reverts, out = [], []
    st.setdefault("installed", int(now))                # judge only changes made after the guard existed (11-25 20:07: the
    since = max(st["installed"], now - TRIAL_S - 1800)  # first run judged 13:00 changes in a different market and undid them)
    for r in log_rows(cfg, 6):
        key = f"{r.get('ts')}:{r.get('path')}"
        if r.get("role") not in LIMITED_ROLES or key in judged or not isinstance(r.get("new"), (int, float)) or (r.get("ts") or 0) < since:
            continue
        t0 = r.get("ts") or 0
        if now - t0 < TRIAL_S:
            continue
        judged.add(key)
        before, nb, _ = _share(ctx.settles, ctx.me, t0 - 3600, t0)
        after, na, _ = _share(ctx.settles, ctx.me, t0, t0 + TRIAL_S)
        node = params
        for k in str(r["path"]).split("."):
            node = node.get(k) if isinstance(node, dict) else None
        verdict = {"path": r["path"], "role": r.get("role"), "old": r.get("old"), "new": r["new"], "share_before": before, "share_after": after}
        if before is not None and after is not None and nb >= 30 and na >= 30 and after <= before - TRIAL_DROP and node == r["new"] \
                and not _hurts(cfg, r["path"], r["new"], r.get("old")):
            reverts.append({"path": r["path"], "value": r.get("old"),
                            "why": f"안전선 시험 실패: {r.get('role')}의 {r['path']} {r.get('old')}→{r['new']} 뒤 1시간 점유율 {before:.0%}→{after:.0%}"})
            verdict["result"] = "reverted"
        else:
            verdict["result"] = "kept"
        out.append(verdict)
    if reverts:
        brain.apply_params(cfg, "guard", reverts, False)
    st["judged"] = sorted(judged)[-300:]
    st["last_trials"] = (out + list(st.get("last_trials") or []))[:20]
    save(cfg, st)
    return out


def breaker(cfg, ctx, now=None):
    """The circuit breaker. Returns the text of a new trip, else None."""
    import brain
    now = now or time.time()
    st = state(cfg)
    s1, t1, n1 = _share(ctx.settles, ctx.me, now - 3600, now)
    s24, t24, _ = _share(ctx.settles, ctx.me, now - 24 * 3600, now)
    rival = max((v for k, v in n1.items() if k != ctx.me), default=0)
    bad = t1 >= 30 and s1 is not None and s24 and (s1 < BREAK_SHARE * s24 or n1[ctx.me] < rival / 2)
    st["strikes"] = st.get("strikes", 0) + 1 if bad else 0
    text = None
    if st["strikes"] >= 2 and st.get("freeze_until", 0) <= now:
        st["freeze_until"] = now + FREEZE_S
        st["trips"] = (st.get("trips") or 0) + 1
        params = S.read_json(OPS / "params.json", {}) or {}
        back = []
        for r in log_rows(cfg, 2):
            if r.get("role") not in LIMITED_ROLES or not isinstance(r.get("new"), (int, float)):
                continue
            node = params
            for k in str(r["path"]).split("."):
                node = node.get(k) if isinstance(node, dict) else None
            if node == r["new"] and not any(b["path"] == r["path"] for b in back) and not _hurts(cfg, r["path"], r["new"], r.get("old")):
                back.append({"path": r["path"], "value": r.get("old"), "why": "안전선 회로 차단: 2시간 안의 역할 변경을 되돌림"})
        if back:
            brain.apply_params(cfg, "guard", back, False)
        text = (f"회로 차단: 1시간 점유율 {s1:.0%} (24시간 {s24:.0%}), 우리 {n1[ctx.me]}건 vs 1위 경쟁 {rival}건 → "
                f"1시간 동안 새 설정 변경 금지, 최근 2시간 역할 변경 {len(back)}개 되돌림")
        st["last_trip"] = {"at": int(now), "text": text, "reverted": back}
    save(cfg, st)
    return text


if __name__ == "__main__":
    print(json.dumps(state(S.config()), ensure_ascii=False, indent=1, default=str))

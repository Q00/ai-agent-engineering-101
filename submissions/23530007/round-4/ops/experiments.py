#!/usr/bin/env python3
"""Policy changes as A/B tests, adopted only when B wins (user 11-25 21:10: "정책을 바꿀 때는 A/B 테스트 해서 좋아지는 쪽으로").

    .venv/bin/python ops/experiments.py                 list experiments and their numbers now
    .venv/bin/python ops/experiments.py start <path> <b-value> [--why "..."]

Both designs are BANDITS (user 11-25 21:15): A and B run together and the share of B moves toward the one that earns
more, P(B better) from a normal approximation, kept within 10-90% while learning; adopted at P >= 95% (dropped at
<= 5%), or at the time limit by P >= 80%.
Two designs, chosen by the setting:
  customer   price.* and reply settings: customers are split by a hash of (experiment, customer) into A (the current
             value) and B. The shop's pricing library reads params.experiments and uses B's value for B's customers, and
             logs {"exp": {name: arm}} with each offer. Metric: gain per customer (sale - fee - cost, offers at least 15
             minutes old, 6 h), and conversion. Decision: 150+ customers per arm; B adopted when it earns 8%+ more per
             customer, dropped when it earns 8%+ less; after 6 h without a difference, A stays.
  switchback everything else (stock, plan, shelf, forum, quote...): the whole shop alternates A and B hour by hour
             (one hour each, starting with B). Metric per hour: our deals, our share of the market's deals, gain, and
             cash change. Decision: 4+ hours of each; B adopted when its share is not lower (by 2+ points) and its gain
             per hour is 5%+ higher and its cash change is not lower; dropped otherwise; 10 hours at most.
The roles (auditor, director, investigator) change a setting that can be tested only through start() (brain.apply_params
calls it): the change becomes an experiment, not a jump. Safety stays: the guard's limits, trials and breaker, and the
self-check's goal rules apply to the values the experiments set. Owner decisions (DECIDED in brain.COMMON), the
self-check's budgets (stock.window_budget, stock.fast_budget) and the endgame are never tested.
watch.py (check_experiments) runs step() every 10 minutes: switches hours, evaluates, adopts or drops, logs every
decision in logs/params.jsonl (role "experiment") and logs/experiments.jsonl.
"""
import argparse
import hashlib
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import status as S  # noqa: E402

PARAMS = OPS / "params.json"
NEVER = ("stock.window_budget", "stock.fast_budget", "forum_minutes", "endgame", "goals", "depth", "clear")
CUSTOMER_PREFIX = ("price.",)
MAX_RUNNING = 3
C_MIN, C_EDGE, C_MAX_H = 150, 0.08, 6
S_MIN_H, S_MAX_H = 4, 10


def p_b_better(a, b):
    """P(mean of b > mean of a), normal approximation on per-unit values (customers or hours)."""
    import math
    if len(a) < 2 or len(b) < 2:
        return 0.5
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    va = sum((x - ma) ** 2 for x in a) / (len(a) - 1)
    vb = sum((x - mb) ** 2 for x in b) / (len(b) - 1)
    se = math.sqrt(va / len(a) + vb / len(b)) or 1.0
    return 0.5 * (1 + math.erf((mb - ma) / se / math.sqrt(2)))


def kind_of(path):
    return "customer" if path.startswith(CUSTOMER_PREFIX) and "hours" not in path and "match" not in path else "switchback"


def arm_of(name, who, share=0.5):
    """1 (B) when the customer's hash falls under B's current share (the bandit moves the share toward the winner)."""
    return 1 if int(hashlib.sha1(f"{name}:{who}".encode()).hexdigest(), 16) % 10000 < share * 10000 else 0


def _get(d, path):
    for k in path.split("."):
        d = d.get(k) if isinstance(d, dict) else None
    return d


def _set(d, path, v):
    keys = path.split(".")
    for k in keys[:-1]:
        d = d.setdefault(k, {})
    d[keys[-1]] = v


def state(cfg):
    return S.read_json(cfg["state_dir"] / "experiments.json", {}) or {}


def save(cfg, st):
    S.write_json_atomic(cfg["state_dir"] / "experiments.json", st)


def _write_params(cfg, mutate, log_rows):
    p = json.loads(PARAMS.read_text(encoding="utf-8"))
    mutate(p)
    p["version"] = int(p.get("version") or 0) + 1
    tmp = PARAMS.with_name(".params.json.tmp")
    tmp.write_text(json.dumps(p, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(PARAMS)
    with open(cfg["dir"] / "logs" / "params.jsonl", "a", encoding="utf-8") as f:
        for r in log_rows:
            f.write(json.dumps(dict(r, role="experiment", ts=int(time.time())), ensure_ascii=False, default=str) + "\n")


def _log(cfg, row):
    with open(cfg["dir"] / "logs" / "experiments.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(dict(row, ts=int(time.time())), ensure_ascii=False, default=str) + "\n")


def start(cfg, path, b, why="", by="operator", now=None, kind=None):
    """Start an experiment on `path` with B = b. Returns (started?, message)."""
    now = now or time.time()
    if any(path == n or path.startswith(n + ".") for n in NEVER):
        return False, f"{path}는 시험하지 않는 설정(사장 결정·자동 예산·마감)"
    st = state(cfg)
    running = [e for e in st.values() if e.get("status") == "running"]
    if any(e["path"] == path for e in running):
        return False, f"{path}는 이미 시험 중"
    if len(running) >= MAX_RUNNING:
        return False, f"시험은 동시에 {MAX_RUNNING}개까지"
    kind = kind or kind_of(path)
    if kind == "customer":                                 # the agent must split customers, else the arms are not real
        import market_db
        recent = [o for o in market_db.jsonl(cfg["dir"] / "state" / "offers.jsonl") if o.get("t", 0) >= now - 3600]
        if not any(o.get("exp") for o in recent):
            kind = "switchback"
    if kind == "switchback" and any(e.get("kind") == "switchback" for e in running):
        return False, "시간 교대 시험은 한 번에 하나만(겹치면 어느 쪽 효과인지 모름): 지금 것이 끝난 뒤"
    p = json.loads(PARAMS.read_text(encoding="utf-8"))
    a = _get(p, path)
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)) or a == b:
        return False, f"{path}: A {a}, B {b} — 숫자가 아니거나 같음"
    name = f"{path}@{int(now)}"
    e = {"name": name, "path": path, "a": a, "b": b, "kind": kind, "by": by, "why": why[:300], "started": int(now), "status": "running",
         "periods": []}
    st[name] = e
    save(cfg, st)
    if kind == "customer":
        _write_params(cfg, lambda q: q.setdefault("experiments", {}).__setitem__(name, {"path": path, "b": b, "kind": "customer", "share": 0.5}),
                      [{"path": "experiments." + name, "old": None, "new": {"path": path, "a": a, "b": b}, "why": f"A/B 시작 ({by}): {why[:160]}"}])
    _log(cfg, {"event": "start", **{k: e[k] for k in ("name", "path", "a", "b", "kind", "by", "why")}})
    return True, f"A/B 시험 시작: {path} A {a} / B {b} ({'손님별' if kind == 'customer' else '1시간씩 번갈아'})"


def _customer_metrics(cfg, ctx, e, now):
    since = e["started"]
    sold = {}
    for ts, w, d in ctx.settles:
        if w == ctx.me and d.get("unit"):
            sold[d["unit"]] = int(d.get("amount") or 0)
    per = {0: defaultdict(lambda: [0, 0]), 1: defaultdict(lambda: [0, 0])}      # arm -> customer -> [gain, bought]
    for o in ctx.real_offers:
        if o.get("t", 0) < since or now - o.get("t", 0) < 900:
            continue
        arm = ((o.get("exp") or {}).get(e["name"]))
        if arm is None:
            arm = arm_of(e["name"], o.get("who"), e.get("share", 0.5))
        c = per[int(arm)][o.get("who")]
        if o.get("unit") in sold:
            amt = sold.pop(o["unit"])
            c[0] += amt - amt // 100 - 210 - int(o.get("cost") or 0)
            c[1] += 1
    out = {}
    for arm, cs in per.items():
        n = len(cs)
        out[arm] = {"customers": n, "gain_per_customer": round(sum(v[0] for v in cs.values()) / n) if n else None,
                    "conversion": round(sum(1 for v in cs.values() if v[1]) / n, 3) if n else None,
                    "_gains": [v[0] for v in cs.values()]}
    return out


def _hour_metrics(cfg, ctx, t0, t1):
    from collections import Counter
    n = Counter(w for ts, w, d in ctx.settles if t0 <= ts < t1)
    cost_of = {o.get("unit"): int(o.get("cost") or 0) for o in ctx.offers}
    gain = 0
    for ts, w, d in ctx.settles:
        if t0 <= ts < t1 and w == ctx.me:
            amt = int(d.get("amount") or 0)
            gain += amt - amt // 100 - 210 - cost_of.get(d.get("unit"), 0)
    import market_db
    ser = (market_db.metrics(cfg).get("networth") or {}).get("series") or []
    at = lambda t: next((r[1] for r in reversed(ser) if r[0] <= t), None)
    c0, c1 = at(t0), at(t1)
    tot = sum(n.values())
    return {"ours": n[ctx.me], "market": tot, "share": round(n[ctx.me] / tot, 3) if tot else None, "gain": gain,
            "cash_change": (c1 - c0) if c0 is not None and c1 is not None else None}


def step(cfg, ctx, now=None):
    """Switch the switchback hours, evaluate everything, adopt or drop. Returns a list of decisions."""
    now = now or time.time()
    st = state(cfg)
    decisions = []
    for name, e in st.items():
        if e.get("status") != "running":
            continue
        if e["kind"] == "customer":
            m = _customer_metrics(cfg, ctx, e, now)
            pb = p_b_better(m[0].pop("_gains"), m[1].pop("_gains"))
            # BANDIT (user 11-25 21:15: use A and B together and turn toward the better one): B's share of customers
            # follows P(B earns more per customer), kept between 10% and 90% while learning
            share = round(min(0.9, max(0.1, pb)), 2) if m[0]["customers"] >= 30 and m[1]["customers"] >= 30 else 0.5
            if abs(share - e.get("share", 0.5)) >= 0.05:
                e["share"] = share
                _write_params(cfg, lambda q, sh=share: (q.setdefault("experiments", {}).get(e["name"]) or {}).__setitem__("share", sh),
                              [{"path": f"experiments.{name}.share", "old": None, "new": share, "why": f"밴딧: B가 더 나을 확률 {pb:.0%}"}])
            e["metrics"] = {**m, "p_b_better": round(pb, 3), "share_b": e.get("share", 0.5)}
            a, b = m[0], m[1]
            hours = (now - e["started"]) / 3600
            verdict = None
            if a["customers"] + b["customers"] >= 2 * C_MIN:
                if pb >= 0.95:
                    verdict = "adopt"
                elif pb <= 0.05:
                    verdict = "drop"
            if verdict is None and hours >= C_MAX_H:
                verdict = "adopt" if pb >= 0.8 else "drop"
        else:
            # one hour per period, B first; record the finished period, then set the next arm
            periods = e["periods"]
            cur = periods[-1] if periods else None
            if cur is None or now >= cur["end"]:
                if cur is not None and "metrics" not in cur:
                    cur["metrics"] = _hour_metrics(cfg, ctx, cur["start"], cur["end"])
                doneA = [p["metrics"].get("gain") or 0 for p in periods if "metrics" in p and p["arm"] == 0]
                doneB = [p["metrics"].get("gain") or 0 for p in periods if "metrics" in p and p["arm"] == 1]
                if len(doneA) < 2 or len(doneB) < 2:
                    arm = 1 if not periods else 1 - cur["arm"]          # learn both first: alternate
                else:                                                  # BANDIT: the next hour goes to an arm with
                    pbh = p_b_better(doneA, doneB)                     # probability P(B better), drawn from the hour
                    draw = int(hashlib.sha1(f"{name}:{len(periods)}".encode()).hexdigest(), 16) % 1000 / 1000
                    arm = 1 if draw < min(0.9, max(0.1, pbh)) else 0
                periods.append({"arm": arm, "start": int(now), "end": int(now + 3600)})
                val = e["b"] if arm == 1 else e["a"]
                _write_params(cfg, lambda q, v=val: _set(q, e["path"], v),
                              [{"path": e["path"], "old": None, "new": val, "why": f"A/B {name}: {'B' if arm else 'A'} 시간 시작"}])
            done = [p for p in periods if "metrics" in p]
            A = [p["metrics"] for p in done if p["arm"] == 0]
            B = [p["metrics"] for p in done if p["arm"] == 1]
            avg = lambda xs, k: (sum(x[k] for x in xs if x.get(k) is not None) / max(1, len([x for x in xs if x.get(k) is not None]))) if xs else None
            e["metrics"] = {"A": {k: avg(A, k) for k in ("share", "gain", "cash_change")}, "B": {k: avg(B, k) for k in ("share", "gain", "cash_change")},
                            "hours": [len(A), len(B)]}
            e["metrics"]["p_b_better"] = round(p_b_better([x.get("gain") or 0 for x in A], [x.get("gain") or 0 for x in B]), 3)
            verdict = None
            if len(A) >= 2 and len(B) >= 2 and len(A) + len(B) >= 2 * S_MIN_H:
                ma, mb = e["metrics"]["A"], e["metrics"]["B"]
                ok_share = (mb["share"] or 0) >= (ma["share"] or 0) - 0.02
                ok_gain = (mb["gain"] or 0) >= (ma["gain"] or 0) * 1.05 and (mb["gain"] or 0) > 0
                ok_cash = (mb["cash_change"] or 0) >= (ma["cash_change"] or 0)
                verdict = "adopt" if ok_share and ok_gain and ok_cash else ("drop" if len(A) + len(B) >= S_MAX_H or not ok_share else None)
        if verdict:
            final = e["b"] if verdict == "adopt" else e["a"]
            e.update(status="adopted" if verdict == "adopt" else "dropped", ended=int(now), final=final)

            def mutate(q, e=e, final=final):
                _set(q, e["path"], final)
                (q.get("experiments") or {}).pop(e["name"], None)
            _write_params(cfg, mutate, [{"path": e["path"], "old": None, "new": final,
                                         "why": f"A/B {name}: {'B 채택' if verdict == 'adopt' else 'A 유지'} — {json.dumps(e.get('metrics'), ensure_ascii=False, default=str)[:220]}"}])
            _log(cfg, {"event": verdict, "name": name, "path": e["path"], "final": final, "metrics": e.get("metrics")})
            decisions.append({"name": name, "path": e["path"], "verdict": verdict, "final": final, "metrics": e.get("metrics")})
    save(cfg, st)
    return decisions


def stop(cfg, name, why="stopped"):
    """End a test and put A back."""
    st = state(cfg)
    e = st.get(name)
    if not e or e.get("status") != "running":
        return False

    def mutate(q, e=e):
        _set(q, e["path"], e["a"])
        (q.get("experiments") or {}).pop(e["name"], None)
    _write_params(cfg, mutate, [{"path": e["path"], "old": None, "new": e["a"], "why": f"A/B {name} 중단: {why}"}])
    e.update(status="stopped", ended=int(time.time()), final=e["a"], stop_why=why)
    save(cfg, st)
    _log(cfg, {"event": "stop", "name": name, "why": why})
    return True


def summary(cfg):
    st = state(cfg)
    return [{k: e.get(k) for k in ("name", "path", "a", "b", "kind", "status", "by", "why", "metrics", "final")} for e in
            sorted(st.values(), key=lambda x: -x["started"])[:10]]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd")
    s1 = sub.add_parser("start")
    s1.add_argument("path")
    s1.add_argument("b", type=float)
    s1.add_argument("--why", default="")
    a = ap.parse_args()
    cfg = S.config()
    if a.cmd == "start":
        print(start(cfg, a.path, a.b, a.why, "operator"))
    else:
        print(json.dumps(summary(cfg), ensure_ascii=False, indent=1, default=str))

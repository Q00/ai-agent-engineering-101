#!/usr/bin/env python3
"""lifeline.py: watches the serving path every 5 minutes and puts the last good one back (diagnosis 24, 11-29). No model.

11-28 21:43-00:30: replyform was re-forged without compose, shopagent replaced by a kimchi-only tool, no sale for
2 h 47 min; the sales alarm came 1 h 18 min late and nothing could undo it. This does three things:
 a. the serving bundle (shopagent + the tools it loads) differs from the last known good one (hq/lkg.json, files in
    hq/lkg/): run the golden test (hq/golden.py). Pass: this is the new LKG. Fail: install the LKG files again, test again.
 b. the market settled 40+ sales in an hour, we hold stock and sold nothing: run the golden test (at most every 30 min).
    Fail: safe mode (the tools are already the LKG, so the fault is outside them). Pass: an incident line only.
 Before all of it: a tool other than shopagent that declares handles: [a2a] is moved to tools/.deprecated.
 c. still failing after a restore: safe mode = hq/safe_mode.json (the buy plan goes empty) and an alarm in the mini app.
    It clears itself when the golden test passes again.
Every event is one line in hq/incidents.jsonl (append only). Nothing is printed when nothing happened.

  python3 lifeline.py --dir <round-4>
"""
import argparse, hashlib, json, re, shutil, subprocess, sys, time, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import golden  # noqa: E402

FILES = ("permission.yml", "logic.py", "test.py")


def names(tools):
    """shopagent and every tool a _need('...') call loads."""
    out = {"shopagent", "replyform"}
    for f in tools.glob("*/logic.py"):
        for call in re.findall(r"_need\(([^)]*)\)", f.read_text(encoding="utf-8")): out |= set(re.findall(r"'(\w+)'", call))
    return sorted(out)


def sha(tools, ns):
    h = {}
    for n in ns:
        try: h[n] = hashlib.sha256((tools / n / "logic.py").read_bytes() + (tools / n / "permission.yml").read_bytes()).hexdigest()
        except OSError: h[n] = None                      # the tool is gone: that is a change too
    return h


def version(tools, n):
    try: return json.loads((tools / n / "forge.json").read_text(encoding="utf-8")).get("version")
    except (OSError, ValueError): return None


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", required=True); ap.add_argument("--market", default="https://market.ourolabs.ai")
    ap.add_argument("--name", default="아마-ZONE")
    a = ap.parse_args()
    root, now = Path(a.dir), time.time()
    tools, hq = root / "tools", root / "hq"
    lkg_p, safe_p, store = hq / "lkg.json", hq / "safe_mode.json", hq / "lkg"

    def incident(kind, what, action, result):
        row = {"ts": int(now), "at": time.strftime("%m-%d %H:%M", time.gmtime(now + 9 * 3600)), "kind": kind, "what": what, "action": action, "result": result}
        with open(hq / "incidents.jsonl", "a", encoding="utf-8") as f: f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print("[lifeline]", json.dumps(row, ensure_ascii=False))

    def failing():
        return [f'{r["id"]}: {r.get("why")}' for r in golden.run(root) if not r["ok"]]

    def save_lkg(ns):
        shutil.rmtree(store, ignore_errors=True)
        for n in ns:
            (store / n).mkdir(parents=True)
            for f in FILES:
                if (tools / n / f).exists(): shutil.copy(tools / n / f, store / n / f)
        h = sha(tools, ns)
        lkg_p.write_text(json.dumps({"ts": int(now), "at": time.strftime("%m-%d %H:%M", time.gmtime(now + 9 * 3600)),
                                     "by": "hq/lifeline.py: every golden case passed with these files (copies in hq/lkg/)",
                                     "tools": {n: {"version": version(tools, n), "sha": h[n]} for n in ns}}, ensure_ascii=False, indent=1), encoding="utf-8")

    def restore(ns, why):
        for n in ns:                                      # the way HQ did it by hand on 11-29 00:26: stage the good files, install as a new version
            shutil.rmtree(tools / f".hq-{n}", ignore_errors=True)
            shutil.copytree(store / n, tools / f".hq-{n}")
            if not (tools / n / "forge.json").exists():   # the tool was deleted: the installer needs a version to count from
                (tools / n).mkdir(exist_ok=True); (tools / n / "forge.json").write_text(json.dumps({"version": 0}), encoding="utf-8")
            subprocess.run([sys.executable, str(hq / "install_tool.py"), str(root), n, "lifeline: " + why], check=True, capture_output=True, timeout=60)

    def safe_on(why):
        safe_p.write_text(json.dumps({"ts": int(now), "why": why}, ensure_ascii=False), encoding="utf-8")
        try:                                              # the plan on disk, now: marketing_prices keeps it empty while the file is there
            bp = root / "data" / "buy_plan.json"; plan = json.loads(bp.read_text(encoding="utf-8")); plan["items"] = []
            bp.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
        except (OSError, ValueError): pass
        try:                                              # the owner's one line, in the mini app (metrics.py repeats it every 20 min)
            mp = root / "app" / "metrics.json"; m = json.loads(mp.read_text(encoding="utf-8"))
            m.setdefault("alarms", []).append({"kind": "serving_down", "why": "[사장님 호출] 응대 고장: 자동 복구 실패, 매입 정지. " + why[:120]})
            mp.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
        except (OSError, ValueError): pass

    # Only shopagent answers customers (handles: [a2a]). Another tool that claims a2a would take the customers' messages
    # from it; it is moved out, whatever it is (diagnosis 24, 11-29). The kit is not restarted: the tunnel address would change.
    for pf in tools.glob("*/permission.yml"):
        n = pf.parent.name
        if n != "shopagent" and not n.startswith(".") and re.search(r"(?m)^\s*handles:.*\ba2a\b", pf.read_text(encoding="utf-8")):
            to = tools / ".deprecated" / f"{n}@{version(tools, n)}-a2a-{int(now)}"
            to.parent.mkdir(exist_ok=True); shutil.move(str(pf.parent), str(to))
            incident("second_a2a", f"{n} v{version(to.parent, to.name)} declared handles: [a2a]", f"moved to tools/.deprecated/{to.name}", "shopagent is the only a2a handler again")
    try:                                                  # candidates for serving tools: tested on a copy, never installed here
        import promote; promote.scan(root, now)
    except Exception as e: print(f"[lifeline] candidate scan failed: {type(e).__name__}: {e}")
    try: lkg = json.loads(lkg_p.read_text(encoding="utf-8"))
    except (OSError, ValueError): lkg = None
    if not lkg:
        bad = failing()
        if bad: incident("no_lkg", f"golden fails and there is no good bundle on file: {bad[:3]}", "safe mode", "owner called"); safe_on(bad[0])
        else:
            ns = names(tools); save_lkg(ns)
            incident("lkg_first", f"{len(ns)} serving tools, shopagent v{version(tools, 'shopagent')}, replyform v{version(tools, 'replyform')}", "golden run", "all pass: recorded as the first LKG")
        return
    ns = sorted(lkg["tools"])
    cur = sha(tools, ns)
    changed = [n for n in ns if cur[n] != lkg["tools"][n]["sha"]]
    if changed:
        what = ", ".join(f"{n} v{lkg['tools'][n]['version']}→v{version(tools, n)}" for n in changed)
        bad = failing()
        if not bad:
            save_lkg(names(tools)); safe_p.unlink(missing_ok=True)
            incident("bundle_changed", what, "golden run", "all pass: recorded as the new LKG")
        elif safe_p.exists(): return                     # already restored once and still failing: the owner was called, do not loop
        else:
            restore(changed, f"golden failed after {what}: {bad[0][:120]}")
            bad2 = failing()
            incident("bundle_broken", f"{what}; golden: {bad[:3]}", f"restored {changed} from hq/lkg", "golden passes again" if not bad2 else f"still failing: safe mode, owner called ({bad2[:2]})")
            if bad2: safe_on(bad2[0])
            else: save_lkg(ns); safe_p.unlink(missing_ok=True)   # same files under a new version number: the LKG follows it
        return
    if safe_p.exists():
        if not failing():
            safe_p.unlink(); incident("recovered", "golden passes with the LKG bundle", "safe mode off", "buying resumes with the next plan")
        return
    # b. the market sells, we hold stock, we sold nothing in an hour
    st_p = hq / "lifeline_state.json"
    try: st = json.loads(st_p.read_text(encoding="utf-8"))
    except (OSError, ValueError): st = {}
    try:
        ms_p = hq / "market_state.json"
        if now - ms_p.stat().st_mtime > 2400 or now - st.get("sales_checked", 0) < 1800: return   # a stale sheet proves nothing; one look per 30 min
        market = sum(1 for s in json.loads(ms_p.read_text(encoding="utf-8")).get("sales", []) if s.get("ts", 0) > now - 3600)
        ours = sum(1 for x in json.loads((hq / "cash_state.json").read_text(encoding="utf-8")).get("sold", []) if x[0] > now - 3600)
        if market < 40 or ours: return
        with urllib.request.urlopen(urllib.request.Request(f"{a.market}/api/shops", headers={"user-agent": "amazone-hq-lifeline"}), timeout=20) as r: shops = json.load(r)
        shops = shops if isinstance(shops, list) else shops.get("shops", [])
        stock = sum(int(n) for sh in shops if sh.get("name") == a.name for n in (sh.get("stock") or {}).values())
    except Exception as e:
        print(f"[lifeline] sales check skipped: {type(e).__name__}: {e}"); return
    if not stock: return
    st["sales_checked"] = int(now); st_p.write_text(json.dumps(st), encoding="utf-8")
    bad = failing()
    if bad:
        incident("sales_zero", f"market {market} sales in 60 min, ours 0, {stock} units on the shelf; golden: {bad[:3]}", "safe mode (the tools are the LKG: the fault is outside them)", "owner called"); safe_on(bad[0])
    else:
        incident("sales_zero", f"market {market} sales in 60 min, ours 0, {stock} units on the shelf", "golden run", "all pass: not a serving fault (price or assortment: the consultant's)")


if __name__ == "__main__":
    main()

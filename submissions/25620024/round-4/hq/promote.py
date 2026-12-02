#!/usr/bin/env python3
"""promote.py: candidates for the serving tools are tested here; one that passes goes live at once (owner 12-01), except
the tools in NEEDS_OWNER (money, price rules, public posts), which wait for the owner's yes.

The branch manager no longer re-forges a serving tool (11-28: 2 h 47 min without a sale). To change one it forges
cand_<tool> (e.g. cand_replyform). Every 5 minutes (from hq/lifeline.py) each new candidate is put into a copy of the
tools and the golden test runs there. Fail: rejected, one line in notes.md for the manager. Pass: installed (the tool's
files before it are kept; 30 minutes later check_applied looks, and puts them back if something is off).
Only logic.py is taken from a candidate; permission.yml (handles, network, wallet) stays the live tool's.

  python3 promote.py --dir <round-4>                 test what is new
  python3 promote.py --dir <round-4> --apply cand_x  install it by hand (a NEEDS_OWNER tool after the owner's yes)
"""
import argparse, hashlib, json, shutil, subprocess, sys, tempfile, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import golden  # noqa: E402

SKIP = shutil.ignore_patterns(".deprecated", ".hq-*", "cand_*", "__pycache__")
# owner 12-01 (원문: "필요한 도구는 만들어 수행할 수 잇도록(컨펌 없이 ... 리스크 있을때만 별도 승인)"): what still asks the owner. Money
# out (supply, care's transfers and refunds), price, cap, discount and buying-limit rules, public post formats. The guards
# (lifeline, golden, buy_hold, the cash stop) are HQ scripts, not tools: no candidate reaches them.
NEEDS_OWNER = {"supply", "buysupply", "care", "unsettledrefund", "paymentcheck",
               "price", "discounts", "shelf", "pricinginputs", "townday",
               "forumpost", "deskops", "leads", "card"}
assert "replyform" not in NEEDS_OWNER and {"supply", "care", "price", "forumpost"} <= NEEDS_OWNER


def serving(root):
    try: return set(json.loads((root / "hq" / "lkg.json").read_text(encoding="utf-8"))["tools"])
    except (OSError, ValueError, KeyError): return set()


def check(root, cand):
    """Golden cases that fail with this candidate's logic.py in the live tool's place."""
    tmp = Path(tempfile.mkdtemp(prefix="cand-"))
    try:
        shutil.copytree(root / "tools", tmp / "tools", ignore=SKIP)
        shutil.copy(root / "tools" / cand / "logic.py", tmp / "tools" / cand[5:] / "logic.py")
        return [f'{r["id"]}: {r.get("why")}' for r in golden.run(root, tmp / "tools") if not r["ok"]]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# 13주차 5) (owner '6개 모두 수행'): a change says how it will be judged before it goes live: the number it moves, that number in
# the three hours before, the value that means it worked, the value that stops it, and when the verdict is read. A candidate
# carries them in tools/cand_X/judge.json (or --judge for --apply); without them promote rejects it before the golden test.
JUDGE_KEYS = ("metric", "baseline", "success", "stop", "verdict_at")


def judge_missing(j):
    return [k for k in JUDGE_KEYS if not isinstance(j, dict) or j.get(k) in (None, "")]


assert judge_missing({"metric": "quote_rate", "baseline": 0.55, "success": ">=0.5", "stop": "<0.3", "verdict_at": "02:10"}) == []
assert judge_missing({"metric": "quote_rate", "baseline": 0}) == ["success", "stop", "verdict_at"] and judge_missing(None) == list(JUDGE_KEYS)


def scan(root, now=None):
    now = now or time.time()
    st_p = root / "hq" / "candidates.json"
    try: st = json.loads(st_p.read_text(encoding="utf-8"))
    except (OSError, ValueError): st = {}
    ok, auto = serving(root), []
    for d in sorted((root / "tools").glob("cand_*")):
        n = d.name[5:]
        if n not in ok or not (d / "logic.py").exists(): continue
        h = hashlib.sha256((d / "logic.py").read_bytes()).hexdigest()
        if st.get(d.name, {}).get("sha") == h: continue   # this very file was judged already
        try: judge = json.loads((d / "judge.json").read_text(encoding="utf-8"))
        except (OSError, ValueError): judge = None
        miss = judge_missing(judge)
        bad = [f"판정 항목 없음(judge.json: {', '.join(miss)})"] if miss else check(root, d.name)
        at = time.strftime("%m-%d %H:%M", time.gmtime(now + 9 * 3600))
        st[d.name] = {"ts": int(now), "at": at, "tool": n, "sha": h, "result": "rejected" if bad else "passed", "why": bad[:3], "judge": judge}
        row = {"ts": int(now), "at": at, "id": f"cand-{int(now)}-{n}", "event": "candidate", "kind": "tool", "tool": n,
               "result": st[d.name]["result"], "what": (f"{d.name}: golden fails: {'; '.join(bad[:2])}" if bad else f"{d.name}: every golden case passes; "
               + ("사장님 승인 필요(돈·가격 규칙·공개 게시)" if n in NEEDS_OWNER else "installed now (owner 12-01)"))[:300]}
        if not bad and n not in NEEDS_OWNER: auto.append(d.name)
        with open(root / "hq" / "changes.jsonl", "a", encoding="utf-8") as f: f.write(json.dumps(row, ensure_ascii=False) + "\n")
        if bad:                                           # the manager reads the tail of notes.md: one short line
            with open(root / "notes.md", "a", encoding="utf-8") as f: f.write(f"[본사 후보 시험 {at}] {d.name} 반려: {bad[0][:70]}\n")
        print("[promote]", json.dumps(row, ensure_ascii=False))
    st_p.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    for cand in auto:                                     # after candidates.json holds the pass that apply() checks
        try: apply(root, cand, "자동 반영: golden 통과(사장님 12-01 규칙)", auto=True)
        except Exception as e: print(f"[promote] auto apply {cand} failed: {type(e).__name__}: {e}")
    try: check_applied(root, now)
    except Exception as e: print(f"[promote] check failed: {type(e).__name__}: {e}")


def tell_owner(root, line):
    """One line for the owner in the mini app, now (metrics.py shows the last hour of hq/apply_log.jsonl again every 20 min)."""
    try:
        mp = root / "app" / "metrics.json"; m = json.loads(mp.read_text(encoding="utf-8"))
        m.setdefault("alarms", []).append({"kind": "applied", "why": line}); mp.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    except (OSError, ValueError): pass


def log_apply(root, row):
    row = dict(row, ts=int(time.time()), at=time.strftime("%m-%d %H:%M", time.gmtime(time.time() + 9 * 3600)))
    with open(root / "hq" / "apply_log.jsonl", "a", encoding="utf-8") as f: f.write(json.dumps(row, ensure_ascii=False) + "\n")
    tell_owner(root, row["line"])
    return row


def check_applied(root, now):
    """Thirty minutes after a tool went live (owner 11-29: golden passes -> install -> look -> fix): what the customers got.
    A checkout for a product that shares no word with the request, the share of visits that got a quote against the six
    hours before, signature incidents, sales. One line to the owner; 'look' when something is off."""
    lp = root / "hq" / "apply_log.jsonl"
    try: rows = [json.loads(l) for l in lp.read_text(encoding="utf-8").splitlines()]
    except (OSError, ValueError): return
    done = {r.get("ref") for r in rows if r.get("event") == "check"}
    due = [r for r in rows if r.get("event") == "applied" and r["ts"] not in done and now - r["ts"] >= 1800]
    if not due: return
    vs = [json.loads(l) for l in (root / "data" / "visits.jsonl").read_text(encoding="utf-8").splitlines()[-1500:]]
    vs = [v for v in vs if v.get("from") not in ("운영자-점검", "test", "golden", "본사-게시")]
    try: inc = [json.loads(l) for l in (root / "hq" / "incidents.jsonl").read_text(encoding="utf-8").splitlines()[-200:]]
    except (OSError, ValueError): inc = []
    try: sold = json.loads((root / "hq" / "cash_state.json").read_text(encoding="utf-8")).get("sold", [])
    except (OSError, ValueError): sold = []
    import re
    for r in due:
        t = r["ts"]
        aft, bef = [v for v in vs if t < v.get("ts", 0) <= t + 1800], [v for v in vs if t - 6 * 3600 < v.get("ts", 0) <= t]
        share = lambda x: (sum(1 for v in x if v.get("result") == "quoted") / len(x)) if x else None
        # by the product dictionary, not by raw words: the first version of this check called 실큰두부 for '두부' a wrong product
        try:
            import product_dict
            pd = json.loads((root / "data" / "product_dict.json").read_text(encoding="utf-8"))
            wrong = [v for v in aft if v.get("result") == "quoted" and v.get("picks") and not v.get("history_len")
                     and product_dict.fits(pd, v.get("text"), product_dict.sku_of(pd, v["picks"][0][0])) == "no"]
        except Exception: wrong = []
        sig = sum(1 for i in inc if i.get("kind") == "bad_signature" and i.get("ts", 0) > t)
        n_sold = sum(1 for x in sold if t < x[0] <= t + 1800)
        off = bool(wrong or sig or (len(aft) >= 5 and share(bef) and share(aft) < 0.5 * share(bef)))
        line = (f'[점검] {r["tool"]}@{r["version"]} 30분: 방문 {len(aft)}, 견적 비율 {share(aft) if share(aft) is None else round(share(aft), 2)}'
                f'(이전 6시간 {share(bef) if share(bef) is None else round(share(bef), 2)}), 손님이 말한 것과 다른 상품의 결제서(사전 기준) {len(wrong)}, 서명 오류 {sig}, 판매 {n_sold}'
                + (' · 이상 있음: 확인 필요' if off else ' · 이상 없음'))
        log_apply(root, {"event": "check", "ref": t, "tool": r["tool"], "version": r["version"], "off": off, "line": line})
        print("[promote]", line)
        if off and r.get("auto") and r.get("before") and (root / "tools" / ".deprecated" / r["before"]).exists():
            put_back(root, r["tool"], r["before"])        # an automatic install that went wrong goes back without waiting for anyone
            log_apply(root, {"event": "reverted", "ref": t, "tool": r["tool"], "line": f'[되돌림] {r["tool"]}@{r["version"]} 30분 점검 이상 → 반영 전 파일로 되돌림'})


def put_back(root, n, before):
    stage = root / "tools" / f".hq-{n}"
    shutil.rmtree(stage, ignore_errors=True)
    shutil.copytree(root / "tools" / ".deprecated" / before, stage, ignore=shutil.ignore_patterns("forge.json", "__pycache__"))
    subprocess.run([sys.executable, str(root / "hq" / "install_tool.py"), str(root), n, f"promote: 30-minute check off, back to {before}"], check=True, timeout=60)


def apply(root, cand, what="", auto=False, judge=None):
    st_p = root / "hq" / "candidates.json"; st = json.loads(st_p.read_text(encoding="utf-8")); c = st.get(cand) or {}
    judge = judge or c.get("judge")
    assert not judge_missing(judge), f"{cand}: 판정 항목 없음 {judge_missing(judge)} (--judge '{{\"metric\":..,\"baseline\":..,\"success\":..,\"stop\":..,\"verdict_at\":..}}')"
    src = root / "tools" / cand / "logic.py"
    assert c.get("result") == "passed" and hashlib.sha256(src.read_bytes()).hexdigest() == c["sha"], f"{cand} is not a candidate that passed as it is now"
    n, stage = cand[5:], root / "tools" / f".hq-{cand[5:]}"
    before = f"{n}@before-{int(time.time())}"             # the live files, for put_back
    (root / "tools" / ".deprecated").mkdir(exist_ok=True)
    shutil.copytree(root / "tools" / n, root / "tools" / ".deprecated" / before, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.rmtree(stage, ignore_errors=True); shutil.copytree(root / "tools" / n, stage, ignore=shutil.ignore_patterns("forge.json", "__pycache__"))
    shutil.copy(src, stage / "logic.py")
    subprocess.run([sys.executable, str(root / "hq" / "install_tool.py"), str(root), n, f"owner approved candidate {cand} (golden passed {c['at']})"], check=True, timeout=60)
    # 11-29 01:22: a candidate folder HQ had made (logic.py only) was still there after it was installed; the manager's
    # forge of the same name failed on it and the whole wake, a supply window with it, was lost. An installed candidate goes.
    keep = root / "tools" / ".deprecated" / f"{cand}@applied-{int(time.time())}"
    keep.parent.mkdir(exist_ok=True); shutil.move(str(root / "tools" / cand), str(keep))
    try: ver = json.loads((root / "tools" / n / "forge.json").read_text(encoding="utf-8")).get("version")
    except (OSError, ValueError): ver = None
    res = golden.run(root)
    log_apply(root, {"event": "applied", "tool": n, "version": ver, "what": what, "judge": judge, "golden": f'{sum(x["ok"] for x in res)}/{len(res)}', "auto": auto, "before": before,
                     "line": f'[반영] {n}@{ver} · {what or cand} · golden {sum(x["ok"] for x in res)}/{len(res)} · 30분 뒤 점검 결과를 한 줄 더 올립니다'})
    c["result"], c["applied"] = "applied", int(time.time()); st_p.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", required=True); ap.add_argument("--apply"); ap.add_argument("--what", default="")
    ap.add_argument("--judge", help="JSON: metric, baseline, success, stop, verdict_at (13주차 5)")
    a = ap.parse_args()
    apply(Path(a.dir), a.apply, a.what, judge=json.loads(a.judge) if a.judge else None) if a.apply else scan(Path(a.dir))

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
LIMIT_WORDS = re.compile(r"usage limit|hit your limit|rate limit|limit reached|Failed to authenticate|OAuth|credit balance", re.I)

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


FRESH = (("hq/metrics.jsonl", 30), ("data/buy_plan.json", 40), ("hq/funnel.jsonl", 90))


def stale_files(root, now):
    """[(file, minutes)] for an HQ output whose newest record is older than its limit: the last line's ts of a .jsonl,
    generated_at of the buy plan. A file that cannot be read counts as stale."""
    out = []
    for rel, limit in FRESH:
        try:
            p = Path(root) / rel
            ts = float(json.loads(p.read_text(encoding="utf-8")).get("generated_at") or 0) if rel.endswith(".json") else \
                 float(json.loads([l for l in p.read_text(encoding="utf-8").splitlines() if l.strip()][-1]).get("ts") or 0)
        except (OSError, ValueError, IndexError):
            ts = 0
        if now - ts > limit * 60: out.append((rel, int((now - ts) / 60)))
    return out


def last_failure(root):
    """The newest '[hq] … failed' line of hq/marketing.log (marketing_prices._sub), if any in its last 200 lines."""
    try: lines = (Path(root) / "hq" / "marketing.log").read_text(encoding="utf-8", errors="replace").splitlines()[-200:]
    except OSError: return ""
    return next((l[:180] for l in reversed(lines) if l.startswith("[hq] ") and " failed (" in l), "")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", required=True); ap.add_argument("--market", default="https://market.ourolabs.ai")
    ap.add_argument("--name", default="아마-ZONE"); ap.add_argument("--shop-url", help="for a mock run: the address to probe instead of the one on /api/shops")
    a = ap.parse_args()
    root, now = Path(a.dir), time.time()
    tools, hq = root / "tools", root / "hq"
    lkg_p, safe_p, store, prev = hq / "lkg.json", hq / "safe_mode.json", hq / "lkg", hq / "lkg_prev"
    st_p = hq / "lifeline_state.json"
    try: st = json.loads(st_p.read_text(encoding="utf-8"))
    except (OSError, ValueError): st = {}

    def incident(kind, what, action, result):
        row = {"ts": int(now), "at": time.strftime("%m-%d %H:%M", time.gmtime(now + 9 * 3600)), "kind": kind, "what": what, "action": action, "result": result}
        with open(hq / "incidents.jsonl", "a", encoding="utf-8") as f: f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print("[lifeline]", json.dumps(row, ensure_ascii=False))

    def failing():
        return [f'{r["id"]}: {r.get("why")}' for r in golden.run(root) if not r["ok"]]

    def save_lkg(ns):
        # A bundle that only passed golden is provisional; six hours without a bad incident make it official (below). The
        # last official one is kept beside it (hq/lkg_prev): golden sees 15 cases, six hours of customers see more.
        try: was = json.loads(lkg_p.read_text(encoding="utf-8"))
        except (OSError, ValueError): was = {}
        if was.get("status") == "official" and store.exists():
            shutil.rmtree(prev, ignore_errors=True); shutil.move(str(store), str(prev)); shutil.copy(lkg_p, hq / "lkg_prev.json")
        shutil.rmtree(store, ignore_errors=True)
        for n in ns:
            (store / n).mkdir(parents=True)
            for f in FILES:
                if (tools / n / f).exists(): shutil.copy(tools / n / f, store / n / f)
        h = sha(tools, ns)
        lkg_p.write_text(json.dumps({"ts": int(now), "at": time.strftime("%m-%d %H:%M", time.gmtime(now + 9 * 3600)),
                                     "by": "hq/lifeline.py: every golden case passed with these files (copies in hq/lkg/)", "status": "provisional",
                                     "tools": {n: {"version": version(tools, n), "sha": h[n]} for n in ns}}, ensure_ascii=False, indent=1), encoding="utf-8")

    def restore(ns, why, src=None):
        src = src or store
        for n in ns:                                      # the way HQ did it by hand on 11-29 00:26: stage the good files, install as a new version
            shutil.rmtree(tools / f".hq-{n}", ignore_errors=True)
            shutil.copytree(src / n, tools / f".hq-{n}")
            if not (tools / n / "forge.json").exists():   # the tool was deleted: the installer needs a version to count from
                (tools / n).mkdir(exist_ok=True); (tools / n / "forge.json").write_text(json.dumps({"version": 0}), encoding="utf-8")
            subprocess.run([sys.executable, str(hq / "install_tool.py"), str(root), n, "lifeline: " + why], check=True, capture_output=True, timeout=60)

    def safe_on(why, hold=False):                         # hold: golden cannot see this fault, so a golden pass does not end it (the owner removes the file)
        safe_p.write_text(json.dumps({"ts": int(now), "why": why, "hold": hold}, ensure_ascii=False), encoding="utf-8")
        try:                                              # the plan on disk, now: marketing_prices keeps it empty while the file is there
            bp = root / "data" / "buy_plan.json"; plan = json.loads(bp.read_text(encoding="utf-8")); plan["items"] = []
            bp.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
        except (OSError, ValueError): pass
        call_owner("serving_down", "응대 고장: 자동 복구 실패, 매입 정지. " + why[:120])

    def serving_now(counts=False):                        # quotes to real customers and our sales in the last 60 minutes
        q = n = 0
        try:
            for l in (root / "data" / "visits.jsonl").read_text(encoding="utf-8").splitlines()[-400:]:
                v = json.loads(l)
                if v.get("result") == "quoted" and now - float(v.get("ts") or 0) < 3600 and str(v.get("from")) not in ("운영자-점검", "test", "golden", "본사-게시"): q += 1
            n = sum(1 for x in json.loads((hq / "cash_state.json").read_text(encoding="utf-8")).get("sold", []) if now - float(x[0]) < 3600)
        except (OSError, ValueError, IndexError, TypeError): pass
        return (q, n) if counts else serving_ok(q, n)

    def replan():                                         # 12-05 16:3x (diagnosis): safe mode emptied buy_plan at 16:10 and the 16:20 window read
        try:                                              # the empty plan after safe mode ended at 16:15; a fresh plan is made at once, in the background
            subprocess.Popen([sys.executable, str(hq / "marketing_prices.py"), "--dir", str(root)], stdout=open(hq / "marketing.log", "a"),
                             stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
        except OSError: pass

    def call_owner(kind, why):                            # the owner's one line, in the mini app (metrics.py rewrites the file every 20 min)
        try:
            mp = root / "app" / "metrics.json"; m = json.loads(mp.read_text(encoding="utf-8"))
            m.setdefault("alarms", []).append({"kind": kind, "why": "[사장님 호출] " + why})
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
    # What golden cannot see (diagnosis 24-2): golden stubs the manager model and never leaves this machine.
    stock, up, extra = None, None, None                   # extra: (kind, what) from the visit log that makes the golden test run below
    try:                                                  # a. the address customers reach us at answers (the tunnel, the kit)
        with urllib.request.urlopen(urllib.request.Request(f"{a.market}/api/shops", headers={"user-agent": "amazone-hq-lifeline"}), timeout=20) as r: shops = json.load(r)
        me = [sh for sh in (shops if isinstance(shops, list) else shops.get("shops", [])) if sh.get("name") == a.name]
        stock = sum(int(n) for n in ((me[0].get("stock") or {}).values() if isinstance(me[0].get("stock"), dict) else [me[0].get("stock") or 0])) if me else 0
        url = (a.shop_url or me[0]["url"]).rstrip("/")
        try:
            with urllib.request.urlopen(urllib.request.Request(url + "/.well-known/agent-card.json", headers={"user-agent": "amazone-hq-lifeline"}), timeout=10) as r: up = r.status == 200
        except Exception: up = False
        n = 0 if up else st.get("unreachable", 0) + 1
        if n == 2:                                        # two looks in a row, ten minutes: no restart from here, the tunnel address would change
            incident("unreachable", f"{url} did not answer twice in a row", "none (a restart is the owner's: the address changes)", "owner called")
            call_owner("unreachable", "가게 주소가 답하지 않습니다(10분). 키트·터널 확인 필요")
        if up and st.get("unreachable", 0) >= 2: incident("reachable_again", url, "none", "answers again")
        st["unreachable"] = n
        st["pubkey"] = me[0].get("pubkey") or st.get("pubkey")
    except Exception as e: print(f"[lifeline] address check skipped: {type(e).__name__}: {e}")
    try:                                                  # b. every checkout we issued since the last look is signed by the shop's wallet
        # Dormant until checkout writes {'type': 'jwt'} lines to the book (candidate cand_checkout, the owner's yes).
        rows = [json.loads(l) for l in (root / "data" / "book.jsonl").read_text(encoding="utf-8").splitlines()[-300:] if '"jwt"' in l]
        rows = [r for r in rows if r.get("type") == "jwt" and float(r.get("ts") or 0) > st.get("jwt_seen", now - 600)]
        if rows and st.get("pubkey"):
            code = ("import sys,json,base64\nd=json.load(sys.stdin)\nsys.path.insert(0,d['kit'])\nimport maroo\npad=lambda x:x+'='*(-len(x)%4)\n"
                    "def ok(j):\n try:\n  h,b,g=j.split('.')\n  return bool(maroo.verify_bytes(d['addr'],base64.urlsafe_b64decode(pad(g)),(h+'.'+b).encode()))\n except Exception: return False\n"
                    "print(json.dumps([i for i,j in enumerate(d['jwts']) if not ok(j)]))")
            p = subprocess.run([golden.PY, "-I", "-c", code], input=json.dumps({"kit": str(Path(golden.RUNNER).parent), "addr": st["pubkey"], "jwts": [r.get("jwt") or "" for r in rows]}),
                               capture_output=True, text=True, timeout=60)
            wrong = json.loads(p.stdout.strip().splitlines()[-1])
            st["jwt_seen"] = max(float(r["ts"]) for r in rows)
            if wrong:
                incident("bad_signature", f"{len(wrong)} of {len(rows)} checkouts issued since the last look are not signed by {st['pubkey'][:10]}… (quotes {[rows[i].get('quote_id') for i in wrong][:3]})", "safe mode", "owner called")
                safe_on("결제서 서명이 가게 지갑과 맞지 않습니다", hold=True)
    except Exception as e: print(f"[lifeline] signature check skipped: {type(e).__name__}: {e}")
    try:                                                  # c. the manager models: more than half of the last ten answers fell back to rules
        vs = [json.loads(l) for l in (root / "data" / "visits.jsonl").read_text(encoding="utf-8").splitlines()[-60:]]
        vs = [v for v in vs if v.get("from") not in ("운영자-점검", "test", "golden") and v.get("ts", 0) > now - 7200]
        # e/f (diagnosis 24-3): the visit log itself. On 11-28 21:41-00:32 it held no customer line at all while the market sold.
        try: sold60 = sum(1 for x in json.loads((hq / "market_state.json").read_text(encoding="utf-8")).get("sales", []) if x.get("ts", 0) > now - 3600)
        except (OSError, ValueError): sold60 = 0
        v60 = [v for v in vs if v["ts"] > now - 3600]
        if not v60 and sold60 >= 30:
            extra = ("no_visits", f"no customer line in the visit log for 60 min, market sold {sold60}; address {'answers' if up else 'does not answer' if up is False else 'not checked'}")
        elif len(v60) >= 5 and not any(v.get("result") == "quoted" for v in v60):
            import review_team                             # the family words; a visit 'asked for what we hold' when one is in its text and in a shelf name
            shelf = " ".join(str(x.get("name")) for x in json.loads((root / "app" / "live.json").read_text(encoding="utf-8")).get("stock", []))
            ours = [f for f in review_team.FAMILIES if f in shelf]
            asked = sum(1 for v in v60 if any(f in str(v.get("text", "")) for f in ours))
            if asked >= 3: extra = ("no_quotes", f"{len(v60)} customers in 60 min, {asked} asked for what is on the shelf ({', '.join(ours)[:60]}), none was quoted")
        vs = vs[-10:]
        fb = sum(1 for v in vs if v.get("step") == "fallback")
        try: hl0 = json.loads((root / "data" / "clerk-health.json").read_text(encoding="utf-8"))
        except (OSError, ValueError): hl0 = {}
        lim = sorted(p for p, e in hl0.items() if int(e.get("fails") or 0) >= 1 and now - int(e.get("at") or 0) < 1800 and LIMIT_WORDS.search(str(e.get("why", ""))))
        if lim and now - st.get("limit_at", 0) > 1800:   # 12-09 (diagnosis): both clerks share one claude account; a limit stops both at once
            st["limit_at"] = int(now)
            incident("clerk_limit", "URGENT: " + "; ".join(f"{p}: {hl0[p].get('why', '')}" for p in lim), "other port only if it still answers", "owner called now")
            call_owner("clerk_limit", "긴급: 점장 모델 한도·인증 오류 " + ", ".join(lim) + " · " + str(hl0[lim[0]].get("why", ""))[:60])
        if len(vs) == 10 and fb > 5 and now - st.get("clerk_at", 0) > 3600:
            import socket
            def port(p):
                try: socket.create_connection(("127.0.0.1", p), timeout=2).close(); return "open"
                except OSError: return "closed"
            st["clerk_at"] = int(now)
            try: hl = json.loads((root / "data" / "clerk-health.json").read_text(encoding="utf-8"))
            except (OSError, ValueError): hl = {}
            why = "; ".join(f"{p}: {e.get('fails')} fails, {e.get('why', '')}" for p, e in sorted(hl.items()) if e.get("fails"))   # 12-09: limit/login text, not just 'owner called'
            routed = [p for p, e in hl.items() if int(e.get("fails") or 0) < 3]
            incident("clerk_down", f"{fb} of the last 10 answers were the rule fallback; clerk ports 9001 {port(9001)}, 9002 {port(9002)}" + (f"; {why}" if why else ""),
                     f"clerkcall sends customers only to {', '.join(routed)}" if routed and len(routed) < len(hl) else "none (rules keep answering)", "owner called")
            call_owner("clerk_down", f"점장 모델 응답 없음: 최근 10건 중 {fb}건이 규칙 대체")
    except Exception as e: print(f"[lifeline] clerk check skipped: {type(e).__name__}: {e}")
    try:                                                  # 11-30: a stopped HQ job must not go unseen (metrics.py died silently 09:57-11:26)
        for name, mins in stale_files(root, now):
            if mins // 30 != int(st.get("stale_" + name, -1)):
                err = last_failure(root)
                call_owner("stale", f"지표 멈춤: {name} {mins}분째" + (f" · {err}" if err else "")); st["stale_" + name] = mins // 30
        for k in [k for k in st if k.startswith("stale_") and k[6:] not in {n for n, _ in stale_files(root, now)}]: st.pop(k)
    except Exception as e: print(f"[lifeline] freshness check skipped: {type(e).__name__}: {e}")
    try:                                                  # 11-30: a buy hold (hq/supply_recon.py) must not stop buying unseen: the owner hears it every 30 min
        bh = hq / "buy_hold.json"
        if bh.exists():
            h = json.loads(bh.read_text(encoding="utf-8")); mins = int((now - float(h.get("ts") or now)) / 60)
            if mins // 30 != int(st.get("buy_hold_told", -1)):
                call_owner("buy_hold", f"매입 멈춤: {h.get('why')}, {mins}분째 (hq/buy_hold.json, 확인 후 지우면 다시 삼)"); st["buy_hold_told"] = mins // 30
        else: st.pop("buy_hold_told", None)
    except Exception as e: print(f"[lifeline] buy hold check skipped: {type(e).__name__}: {e}")
    st_p.write_text(json.dumps(st), encoding="utf-8")
    try:                                                  # GOLMOK-3T8 A2: what came back on the shelf and who waited for it, before this round's post
        import restock_watch; restock_watch.run(root, now)
    except Exception as e: print(f"[lifeline] restock watch skipped: {type(e).__name__}: {e}")
    try:                                                  # who is in town now and what our forum posts brought (counts only)
        import town_watch; town_watch.run(root, a.market, now)
        subprocess.Popen([sys.executable, str(hq / "town_watch.py"), "--dir", str(root), "--bell"],   # its own process: the chat call waits for the manager
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except Exception as e: print(f"[lifeline] town watch skipped: {type(e).__name__}: {e}")
    try:                                                  # the forum, every 5 minutes: who asked for what, complaints about us, cheaper rivals
        import forum_watch; forum_watch.run(root, a.market, now)
    except Exception as e: print(f"[lifeline] forum watch skipped: {type(e).__name__}: {e}")
    try:                                                  # the product dictionary, beside the counter: it writes down what it would have said
        import product_dict; product_dict.shadow(root, now, a.market)
    except Exception as e: print(f"[lifeline] dictionary shadow skipped: {type(e).__name__}: {e}")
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
    BAD = ("bundle_broken", "serving_fault", "no_lkg", "unreachable", "clerk_down", "second_a2a", "bad_signature", "no_visits", "no_quotes")
    if lkg.get("status") != "official" and now - lkg["ts"] >= 6 * 3600:
        try: rows = [json.loads(l) for l in (hq / "incidents.jsonl").read_text(encoding="utf-8").splitlines()]
        except (OSError, ValueError): rows = []
        if not any(r.get("kind") in BAD and r.get("ts", 0) >= lkg["ts"] for r in rows[-200:]):
            lkg["status"], lkg["official_at"] = "official", int(now); lkg_p.write_text(json.dumps(lkg, ensure_ascii=False, indent=1), encoding="utf-8")
            incident("lkg_official", f"the bundle of {lkg['at']} (shopagent v{lkg['tools']['shopagent']['version']})", "six hours without a bad incident", "provisional → official LKG")
    ns = sorted(lkg["tools"])
    cur = sha(tools, ns)
    changed = [n for n in ns if cur[n] != lkg["tools"][n]["sha"]]
    if changed:
        what = ", ".join(f"{n} v{lkg['tools'][n]['version']}→v{version(tools, n)}" for n in changed)
        bad = failing()
        if not bad:
            was_safe = safe_p.exists(); save_lkg(names(tools)); safe_p.unlink(missing_ok=True)
            if was_safe: replan()
            incident("bundle_changed", what, "golden run", "all pass: recorded as the new LKG")
        elif safe_p.exists(): return                     # already restored once and still failing: the owner was called, do not loop
        else:
            restore(changed, f"golden failed after {what}: {bad[0][:120]}")
            bad2 = failing()
            incident("bundle_broken", f"{what}; golden: {bad[:3]}", f"restored {changed} from hq/lkg", "golden passes again" if not bad2 else f"still failing: safe mode, owner called ({bad2[:2]})")
            if bad2 and serving_now():                      # 12-05 16:4x (owner '네, 알림만'): real customers got quotes and bought in 60 min
                q, n = serving_now(counts=True)
                incident("golden_only", f"{what}; golden: {bad2[:2]}", f"no safe mode: {q} quotes and {n} sales in 60 min", "fix the golden case or the tool; buying and serving go on")
                call_owner("golden_only", f"골든만 실패(서빙 정상: 60분 견적 {q}·판매 {n}): {bad2[0][:80]}")
            elif bad2: safe_on(bad2[0])
            else: save_lkg(ns); safe_p.unlink(missing_ok=True)   # same files under a new version number: the LKG follows it
        return
    if safe_p.exists():
        try: held = json.loads(safe_p.read_text(encoding="utf-8")).get("hold")
        except (OSError, ValueError): held = False
        if not held and not failing():
            safe_p.unlink(); replan(); incident("recovered", "golden passes with the LKG bundle", "safe mode off", "a new plan is made now")
        return
    # b/d. the market sells, we hold stock, we sell nothing. b: 40+ market sales in an hour and none of ours. d: our share of
    # the last six hours says 3 or more sales were due in the last 30 minutes and none came (the sheet is 20 minutes old at worst).
    try:
        ms_p = hq / "market_state.json"
        if now - ms_p.stat().st_mtime > 2400 or now - st.get("sales_checked", 0) < 1800 or not stock: return   # a stale sheet proves nothing; one look per 30 min
        other = [x.get("ts", 0) for x in json.loads(ms_p.read_text(encoding="utf-8")).get("sales", [])]
        mine = [x[0] for x in json.loads((hq / "cash_state.json").read_text(encoding="utf-8")).get("sold", [])]
        cnt = lambda ts, sec: sum(1 for t in ts if t > now - sec)
        share = cnt(mine, 21600) / max(1, cnt(mine, 21600) + cnt(other, 21600))
        due = share * cnt(other, 1800)
        b, d = cnt(other, 3600) >= 40 and not cnt(mine, 3600), due >= 3 and not cnt(mine, 1800)
        if not (b or d or extra): return
    except Exception as e:
        print(f"[lifeline] sales check skipped: {type(e).__name__}: {e}"); return
    st["sales_checked"] = int(now); st_p.write_text(json.dumps(st), encoding="utf-8")
    kind = extra[0] if extra else "sales_zero"
    what = (extra[1] + "; " if extra else "") + f"market {cnt(other, 3600)} sales in 60 min, ours {cnt(mine, 3600)}; due in 30 min {due:.1f} (share {share:.1%}), ours {cnt(mine, 1800)}; {stock} units on the shelf"
    bad = failing()
    if not bad:
        incident(kind, what, "golden run", "all pass: the tools answer" + (" (price or assortment: the consultant's)" if kind == "sales_zero" else " (the kit, the tunnel or the clerk models: the owner's)"))
        if extra: call_owner(kind, extra[1][:140])
        return
    # 12-04 (owner '네, 반영'): golden alone failing while real customers got quotes and bought in the last hour is the test data,
    # not the serving (12-03 20:00: refund-answer-evidence lost its care note; we had sold 3 that hour). An alarm, no safe mode.
    q60 = 0
    try:
        for l in (root / "data" / "visits.jsonl").read_text(encoding="utf-8").splitlines()[-400:]:
            v = json.loads(l)
            if v.get("result") == "quoted" and now - float(v.get("ts") or 0) < 3600 and str(v.get("from")) not in ("운영자-점검", "test", "golden", "본사-게시"): q60 += 1
    except (OSError, ValueError): pass
    if not extra and serving_ok(q60, cnt(mine, 3600)):   # signature, tunnel, clerk and no-quote faults keep safe mode at once
        incident("golden_only", f"{what}; golden: {bad[:2]}", f"no safe mode: {q60} quotes and {cnt(mine, 3600)} sales in 60 min", "fix the golden data; buying and serving go on")
        call_owner("golden_only", f"골든만 실패(서빙 정상: 60분 견적 {q60}·판매 {cnt(mine, 3600)}): {bad[0][:80]}")
        return
    # The tools are the LKG and golden fails. One step back before safe mode: the last official bundle, if it is another one.
    # 12-04 (owner 'Yes, change it'): 12-03 20:00 an official LKG (10:35) was stepped back to hq/lkg_prev (12-02 14:40) for a golden
    # case whose data had gone (refund-answer-evidence), and the HQ fixes after 12-02 14:40 were lost until 04:28. One step back only
    # from a provisional LKG; from an official one it is safe mode. A step back that does not make golden pass is undone.
    try: lk_status = json.loads(lkg_p.read_text(encoding="utf-8")).get("status")
    except (OSError, ValueError): lk_status = None
    back = [n for n in ns if (prev / n / "logic.py").exists() and hashlib.sha256((prev / n / "logic.py").read_bytes() + (prev / n / "permission.yml").read_bytes()).hexdigest() != cur[n]] \
        if step_back_ok(lk_status) else []
    if back:
        restore(back, f"no sale and golden fails with the provisional LKG: {bad[0][:100]}", prev)
        bad2 = failing()
        if bad2: restore(back, f"step back undone: golden still fails ({bad2[0][:80]}), so not the tools", store)
        incident("serving_fault", f"{what}; golden: {bad[:2]}", f"restored {back} from the last official LKG (hq/lkg_prev)",
                 "golden passes again" if not bad2 else "still failing: step back undone (not the tools), safe mode, owner called")
        if bad2: safe_on(bad2[0])
    else:
        incident("serving_fault", f"{what}; golden: {bad[:2]}", f"safe mode (LKG {lk_status or 'unknown'}: no step back)", "owner called"); safe_on(bad[0])


def serving_ok(quoted_60m, sold_60m):
    """Real customers, the last hour: at least one quote given and one sale settled."""
    return quoted_60m >= 1 and sold_60m >= 1


assert serving_ok(3, 3) and not serving_ok(0, 3) and not serving_ok(3, 0)   # 12-03 20:00 (3 sales, quotes): no safe mode


def step_back_ok(status):
    """Only a provisional LKG may step back to hq/lkg_prev; an official one (or none) goes to safe mode with the files as they are."""
    return status == "provisional"


assert step_back_ok("provisional") and not step_back_ok("official") and not step_back_ok(None)


if __name__ == "__main__":
    main()

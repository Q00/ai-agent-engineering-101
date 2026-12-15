#!/usr/bin/env python3
"""One cycle of the lee-sungsoo meta agent: layer 2 of the meta-harness, running on labpc itself.

  /usr/bin/python3 cycle.py                 one cycle (cron runs this through run_cycle.sh every 3 hours)
  /usr/bin/python3 cycle.py --judge fake:<file.json>    use a canned answer instead of codex (tests)

Steps (the port of the bot's meta-harness skill): 1 measure, 2 diagnose and 3 propose the next goal (the model,
through judge.py), then code only: limits (limits.py), tool-block tests in the jail (blocktest.py),
offline tool replay (replay.py), `deploy.py --check`, 4 deploy or record, 5 roll back on request, 6 report.

The model never acts. It writes a diagnosis, an optional goal text and a small JSON proposal; this file decides.
Mode is 'dry' unless the owner created the LIVE file and the dry period (8 cycles over 24 h) is complete; in dry
mode deploy.py is called with --check only and the measured economics snapshot is published.
State lives next to this file: runs/<ts>/, decisions.jsonl, decisions_scored.jsonl, needs_owner.jsonl, queue.json,
own.json, peer/orca/ (diagnosis files of the other harness, put there to be scored), LIVE, STOP.

Every decision carries a record (alternatives, expected effect, a check at a set time, confidence; scoring.py).
A later cycle scores it with its own measurement once the check time has passed.
"""

import difflib
import tool_management
import hashlib
import json
from pathlib import Path
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import competitor  # noqa: E402
import digest  # noqa: E402
import forum_metrics  # noqa: E402
import jail  # noqa: E402
import judge  # noqa: E402
import limits  # noqa: E402
import policy_ranges  # noqa: E402
import policy_store  # noqa: E402
import rule_review  # noqa: E402
import scoring  # noqa: E402
import toolsource  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import deploy as deploy_rules  # noqa: E402

ROOT = jail.ROOT
AG = ROOT + "/agent"
MD = ROOT + "/meta"
A = jail.A
STATE = os.environ.get("R4META_STATE", A)
PY = "/usr/bin/python3" if os.path.exists("/usr/bin/python3") else sys.executable
HOURS = 3
TICK_S = 600  # layer 1 (watchdog.py) starts from cron every 10 minutes and stamps its line with its start time
TICK_WAIT_S = float(os.environ.get("R4META_STATE_WAIT", 180))
SUPPLY_CHECK_ERROR = f"supply window open or opening within {limits.WINDOW_MARGIN_S} s"
DEFERRED_FILE = "deferred_deploy.json"
DISPATCH_TIME_LIMITS = {
    "supply_window", "deploy_rate", "strategy_daily_cap", "one_at_a_time", "evaluation_overlap", "queue_time",
}
DISPATCH_TIME_ERRORS = re.compile(
    r"wait for evaluation of \S+|\S+ has not passed its 10-minute check yet(?: \(check10_ok_at, watchdog.py\))?"
    r"|a queued deploy must wait 2\.5 hours since the last deployment"
    r"|two strategy deployments already started today \(KST\)"
    r"|\S+ may not deploy before its not_before time|\S+ waits until \S+ is kept"
)
KIT_ENV = {"python": jail.VENV + "/bin/python", "runner": jail.RUNNER}  # for ctx/kit/precheck.py
# Self-fix of this agent's own measurement and digest code (autonomy casebook fix 4, 2026-12-03). New limits only;
# none of the guardrail numbers in limits.py changes.
CODE = os.environ.get("R4META_CODE", A)  # where a self-fix of digest.py lands (tests point this at a copy)
SELFFIX_FILES = {"digest.py": CODE + "/digest.py", "measure.py": os.environ.get("R4META_SELFFIX_MEASURE", MD + "/measure.py")}
SELFFIX_TESTS = ("test_digest.py", "test_measure.py", "test_scoring.py", "test_limits.py")
SELFFIX_MAX_DELTA = 6000  # characters added + removed in one file per cycle
SELFFIX_TOKENS = ("subprocess", "socket", "urllib", "requests", "http.client", "os.system", "os.popen", "shutil.rmtree",
                  "os.remove", "os.unlink", ".unlink(", "rmdir", "auth.json", "secrets", ".kit", "kit.pay", "exec(",
                  "eval(", "__import__", "ctypes", "wallet", "private_key")
QUEUE_OPS_MAX = 6


def rd(p, d):
    try:
        return json.load(open(p))
    except Exception:
        return d


def jl(p, n=5000):
    try:
        lines = open(p, errors="replace").readlines()[-n:]
    except Exception:
        return []
    out = []
    for l in lines:
        try:
            out.append(json.loads(l))
        except Exception:
            pass
    return out


def wr(p, obj):
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def put(p, text):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(text)


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def dispatch_time_error(message):
    return isinstance(message, str) and (message == SUPPLY_CHECK_ERROR
                                         or DISPATCH_TIME_ERRORS.fullmatch(message) is not None)


def kst(ts=None):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


def restock_state(timeout=20):
    if os.environ.get("R4META_RESTOCK"):  # tests
        return json.loads(os.environ["R4META_RESTOCK"])
    try:
        return json.load(
            urllib.request.urlopen("https://market.ourolabs.ai/api/restock", timeout=timeout)
        )
    except Exception:
        return {}


# ---------------------------------------------------------------- 1. measure


def wait_for_tick(now, wait=None, step=2.0):
    """The cycle and layer 1 start from cron in the same minute, and layer 1 needs some seconds to write its line
    (18:20 on 2026-12-02: the cycle measured from the 18:10 line). Waits, at most `wait` seconds, until state.jsonl
    holds the line of the tick due at or before `now`. Returns what happened; when the line never came, the newest
    line is used as it is and the digest says so."""
    wait = TICK_WAIT_S if wait is None else wait
    due = int(now // TICK_S * TICK_S)
    t0 = time.time()
    while True:
        last = ((jl(MD + "/state.jsonl", 1) or [{}])[-1]).get("ts") or 0
        left = wait - (time.time() - t0)
        if last >= due or left <= 0:
            break
        time.sleep(min(step, left))
    return {"due": due, "last_ts": last, "fresh": last >= due, "waited_s": round(time.time() - t0), "limit_s": int(wait)}


def measure(run, tick=None):
    try:
        if os.environ.get("R4META_NO_SCORECARD"):
            raise RuntimeError("skipped (test)")
        import scorecard

        stock_path = AG + "/data/stock.json"
        stock = {}
        stock_at = None
        if os.path.isfile(stock_path):
            stock_at = os.stat(stock_path).st_mtime
            stock = rd(stock_path, {}) or {}
            if "units" not in stock or os.stat(stock_path).st_mtime != stock_at:
                stock_at = None
        sc = scorecard.main(HOURS, jl(AG + "/data/book.jsonl"), stock.get("units") or [], stock_at)
    except Exception as e:
        sc = {"error": str(e)[:200]}
    bounds = []
    if sc.get("ledger_from") is not None:
        bounds = [str(max(sc["ledger_from"], sc["ts"] - 12 * 3600)), str(sc["ts"])]
    p = subprocess.run(
        [PY, MD + "/measure.py", str(HOURS), *bounds],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if p.returncode:
        raise RuntimeError("measure.py failed: " + p.stderr[-300:])
    m = json.loads(p.stdout.strip().splitlines()[-1])
    for key in ("economics", "economics_error"):
        if sc.get(key):
            m[key] = sc[key]
    if sc.get("ledger_head") is not None and not os.environ.get("R4META_ROOT"):
        try:
            board = scorecard.get("/api/board")["shops"]
            shops = scorecard.get("/api/shops")["shops"]
            comparison = competitor.measure(
                jl(scorecard.CACHE, 100000), sc["ts"], board, shops, sc.get("economics"), stock_at=int(time.time())
            )
            if comparison:
                wr(run + "/ctx/competitor_gaps.json", comparison)
                m["competition"] = dict(comparison, products=competitor.priorities(comparison))
        except (OSError, KeyError, TypeError, ValueError) as e:
            m["competition_error"] = f"{type(e).__name__}: {str(e)[:150]}"
    if tick:
        m["tick_wait"] = tick
    deploys = rd(MD + "/deploys.json", [])
    if not os.environ.get("R4META_ROOT"):
        m["forum"] = forum_metrics.measure(A + "/cache/forum.json", m["ts"], deploys)
    if sc.get("ledger_head") is not None and not os.environ.get("R4META_ROOT"):
        try:
            import sales_flow
            m["sales_flow"] = sales_flow.measure(AG,scorecard.CACHE,int(sc.get("ts") or m["ts"]),jl)
        except (ValueError,KeyError,TypeError,OSError,IndexError,AttributeError) as exc:
            m["sales_flow_error"] = type(exc).__name__
    wr(run + "/ctx/measure.json", m)
    chk = {
        "deploys": deploys,
        "state_last": (jl(MD + "/state.jsonl", 1) or [{}])[-1],
        "alerts": jl(MD + "/alerts.jsonl", 3),
    }
    wr(run + "/ctx/check.json", chk)
    wr(run + "/ctx/scorecard.json", sc)
    return m, chk, sc


def publish_economics(economics, path, now):
    """Publish the latest complete SKU table, keeping the last valid snapshot on measurement failure."""
    if not economics or not economics.get("products") or not economics.get("end"):
        return False
    end = economics["end"]
    if not now - HOURS * 3600 <= end <= now or end < (rd(path, {}) or {}).get("end", 0):
        return False
    wr(path, economics if "leader" in economics else {key: economics[key] for key in ("start", "end", "products")})
    return True


def score_decisions(cycles, now, mx, deploys):
    """Scores every decision whose check time has passed with this cycle's numbers: this loop's own decisions and
    those of the other harness found in peer/orca/. New lines go to decisions_scored.jsonl. Returns (new lines,
    checks still waiting)."""
    scored = jl(STATE + "/decisions_scored.jsonl", 5000)
    peers = scoring.peer_decisions(STATE + "/peer/orca", "orca")
    deploys = deploys + [entry for entry in policy_store.history(MD)
                         if entry.get("status") in ("watch", "kept", "rolled_back")]
    new, waiting = scoring.run([d for d in cycles if d.get("ok")], peers, scored, now, mx, deploys)
    if new:
        with open(STATE + "/decisions_scored.jsonl", "a") as f:
            for s in new:
                f.write(json.dumps(s, ensure_ascii=False) + "\n")
    return new, waiting


def draft_from_output(live, goal, directory, sources):
    draft = dict(live, goal=goal)
    patch = toolsource.read_draft(directory, sources)
    if patch:
        draft[toolsource.PATCH] = patch
    return draft


def source_code_pair(sources, draft):
    if sources is None:
        return None
    return (
        toolsource.block_map(sources),
        toolsource.block_map(toolsource.candidate_sources(sources, draft.get(toolsource.PATCH, {}), draft["goal"])),
    )


def draft_changes(live, draft, sources):
    if sources is None:
        return limits.changed_tools(live["goal"], draft["goal"])
    candidate = toolsource.candidate_sources(sources, draft.get(toolsource.PATCH, {}), draft["goal"])
    return sorted(name for name, entry in candidate.items() if entry != sources.get(name))


def keep_drafts(run, queue, now, live):
    """Corrected drafts the model wrote this cycle (out/draft.<version>.goal.txt, at most 4) are kept in own_drafts/,
    one per version, so later cycles start from them instead of writing them again. The program checks each one
    itself (model-authored limits for a first draft, queue limits for a correction, and changed tool tests in the jail).
    This check does not edit the queue."""
    out, idx, n = run + "/out", rd(STATE + "/own_drafts/index.json", {}) or {}, 0
    for g in sorted(os.listdir(out))[:60] if os.path.isdir(out) else []:
        mt = re.fullmatch(r"draft\.([A-Za-z0-9._-]{1,24})\.goal\.txt", g)
        if not mt or n >= 4 or not 0 < os.path.getsize(f"{out}/{g}") < 200000:
            continue
        n += 1
        text, ver = open(f"{out}/{g}", errors="replace").read(), mt.group(1)
        e = next((e for e in queue.get("entries", []) if e.get("version") == ver), None)
        d = rd(f"{STATE}/{e['draft']}", None) if e and e.get("draft") else None
        put(f"{STATE}/own_drafts/{g}", text)
        try:
            sources = toolsource.read(AG + "/toolsrc")
            draft = draft_from_output(live, text, f"{out}/draft.{ver}.toolsrc", sources)
            patch = draft.get(toolsource.PATCH, {})
            patch_path = f"{STATE}/own_drafts/draft.{ver}.toolsrc.json"
            if patch or os.path.isfile(patch_path):
                wr(patch_path, patch)
            first_draft = bool(e and not e.get("draft"))
            lim = sorted({c for c, _ in limits.check_content(live, draft, first_draft, sources)})
            res, errors = ({}, []) if sources is not None and lim else block_tests(
                run, live["goal"], text, tag="." + ver, code=source_code_pair(sources, draft)
            )
            checked = {"limits": lim, "tests": {t: bool(r.get("pass")) for t, r in res.items()},
                       "tests_ran": not errors and (bool(res) or not draft_changes(live, draft, sources)),
                       "patch_sha": sha(json.dumps(patch, sort_keys=True))}
        except Exception as e:
            checked = {"error": f"{type(e).__name__}: {e}"[:160]}
        idx[ver] = {"run": os.path.basename(run), "ts": int(now), "chars": len(text), "sha": sha(text), "queue_sha": sha(d["goal"]) if d else None, "checked": checked}
    if n:
        wr(STATE + "/own_drafts/index.json", idx)
    return n


def git_commit(repo, paths, msg):
    """Commits this agent's own files (queue, drafts, digest, tests) so every change it makes has a record."""
    try:
        g = ["git", "-C", repo, "-c", "user.name=meta-agent", "-c", "user.email=meta-agent@labpc.local"]  # cron has no git identity
        subprocess.run(g + ["add", "--", *paths], capture_output=True, timeout=60)
        p = subprocess.run(g + ["commit", "-q", "-m", msg, "--", *paths], capture_output=True, text=True, timeout=60)
        return p.returncode == 0
    except Exception:
        return False


def write_queue(queue):
    """Apply fast defaults when an error fix or an owner-approved release is registered."""
    path = STATE + "/queue.json"
    prior = {row["version"]: row for row in rd(path, {}).get("entries", [])}
    for row in queue.get("entries", []):
        old = prior.get(row["version"], {})
        if (row.get("status", "queued") == "queued"
                and (row.get("error_fix") is True or row.get("owner_approval"))
                and (not old or any(row.get(key) != old.get(key)
                                    for key in ("draft", "draft_at", "error_fix", "owner_approval")))):
            row.setdefault("fast", True)
    wr(path, queue)


def queue_view(queue, now):
    """The queue as Markdown (queue_view.md): the read-only copy the Mac side reads instead of keeping its own."""
    o = [f"# 배포 대기열 (원본: labpc ~/r4-v1/meta/agent/queue.json, {kst(now)} 기준)", "",
         "이 파일은 읽기용 사본입니다. 순서와 초안은 메타 에이전트가 queue_ops로 바꾸고, 사람 쪽 변경은 queue.json에 직접 합니다.", ""]
    for e in queue.get("entries", []):
        o.append(f"- {e.get('version')} [{e.get('status', 'queued')}] {e.get('what', '')}"
                 + (f"; 초안 {e['draft']} ({e.get('draft_by', 'owner')})" if e.get("draft") else "; 초안 없음")
                 + (f"; 도구 {e['tools']}" if e.get("tools") else "")
                 + (f"; 조건 {e['requires']}" if e.get("requires") else "")
                 + ("; 필수 즉시 배포" if e.get("fast") is True else "")
                 + (f"; 보류 이유 {e['held']}" if e.get("held") else "")
                 + (f"; 대체 이유: {e['superseded_why']}" if e.get("superseded_why") else ""))
    o += ["", f"- 보류(deny): {queue.get('deny') or []}"]
    for x in queue.get("candidates") or []:
        o.append(f"- 후보: {x}")
    return "\n".join(o) + "\n"


def read_queue_ops(run):
    path = run + "/out/queue_ops.json"
    raw = rd(path, None) if os.path.isfile(path) else []
    ops = raw.get("ops") if isinstance(raw, dict) else raw
    return ops[:QUEUE_OPS_MAX] if isinstance(ops, list) else None


def apply_queue_ops(run, queue, live, deploys, now, ops, *, incident_review=False):
    """The agent's write access to its queue (autonomy casebook fix 3): out/queue_ops.json holds at most QUEUE_OPS_MAX
    ops. reorder (every queued entry once, in the new order), supersede (a queued entry that no longer applies, with
    why), draft (put this cycle's own draft out/draft.<v>.goal.txt into an entry, or a new entry with new: true), and
    candidate (one line). A draft enters only when the program's own check of it this cycle (own_drafts/index.json)
    found no content limit with the model's limits (block_size, protected_tool, ...) and every changed tool test passed;
    the entry is marked draft_by meta-agent so a later deploy of it is checked as the model's own goal. The tools list
    is the program's: the tools whose blocks the draft changes. Holds, requires, deny and the owner's drafts of other
    entries are never touched. Every op and its result goes to queue_log.jsonl; queue.json and drafts/ are committed."""
    if ops is None:
        return [{"op": None, "ok": False, "why": "queue_ops.json is not a list of ops"}]
    if not ops:
        return []
    idx = rd(STATE + "/own_drafts/index.json", {}) or {}
    entries = queue.setdefault("entries", [])
    find = lambda v: next((e for e in entries if e.get("version") == v), None)
    res, files = [], ["queue.json"]
    for op in ops:
        k = op.get("op") if isinstance(op, dict) else None
        r = {"op": k, "version": op.get("version") if isinstance(op, dict) else None, "ok": False}
        queued = [e for e in entries if e.get("status", "queued") == "queued"]
        if k == "reorder":
            order = [str(x) for x in op.get("order") or []]
            if sorted(order) != sorted(e.get("version") for e in queued):
                r["why"] = f"order must name every queued entry once: {[e.get('version') for e in queued]}"
            else:
                entries[:] = [e for e in entries if e not in queued] + [find(v) for v in order]
                r.update(ok=True, order=order)
        elif k == "supersede":
            e, why = find(op.get("version")), str(op.get("why") or "").strip()
            if not e or e.get("status", "queued") != "queued":
                r["why"] = "only a queued entry can be superseded"
            elif len(why) < 10:
                r["why"] = "say why (one sentence)"
            else:
                e.update(status="superseded", superseded_why=why[:300], superseded_by="meta-agent", superseded_at=int(now))
                r["ok"] = True
        elif k == "candidate":
            t = str(op.get("text") or "").strip()
            if 10 <= len(t) <= 400 and sum(1 for x in res if x["op"] == "candidate") < 3:
                queue.setdefault("candidates", []).append(f"{t} (메타 에이전트 {kst(now)})")
                r["ok"] = True
            else:
                r["why"] = "a candidate is one line of 10 to 400 characters, at most 3 per cycle"
        elif k == "draft":
            ver = str(op.get("version") or "")
            f = f"{run}/out/draft.{ver}.goal.txt"
            text = open(f, errors="replace").read() if os.path.isfile(f) else None
            x = idx.get(ver) or {}
            e = find(ver)
            sources = toolsource.read(AG + "/toolsrc")
            chk = x.get("checked") or {}
            try:
                draft = draft_from_output(live, text, f"{run}/out/draft.{ver}.toolsrc", sources) if text else None
                lim = limits.check_content(live, draft, True, sources) if draft else []
            except (ValueError, OSError) as exc:
                lim = [("toolsrc", str(exc))]
                draft = None
            patch_sha = sha(json.dumps((draft or {}).get(toolsource.PATCH, {}), sort_keys=True))
            if not text:
                r["why"] = f"no out/draft.{ver}.goal.txt this cycle"
            elif (x.get("sha") != sha(text) or x.get("run") != os.path.basename(run)
                  or (chk.get("patch_sha") is not None and chk["patch_sha"] != patch_sha)):
                r["why"] = "the program did not check this draft this cycle"
            elif lim:
                r["why"] = "the model's content limits: " + "; ".join(f"{c}: {m}" for c, m in lim)[:300]
            elif not chk.get("tests_ran") or not all((chk.get("tests") or {}).values()):
                r["why"] = f"changed tool tests did not all pass: {chk.get('tests')}"
            elif e and e.get("status", "queued") != "queued":
                r["why"] = f"{ver} is {e.get('status')}, not queued"
            elif not e and not op.get("new"):
                r["why"] = f"{ver} is not in the queue (add it with new: true)"
            elif not e and limits.check_version(ver, deploys, queue.get("deny") or [], versions_taken(queue)):
                r["why"] = "; ".join(m for _, m in limits.check_version(ver, deploys, queue.get("deny") or [], versions_taken(queue)))
            else:
                dp = f"drafts/agent.{ver}.json"
                if os.path.isfile(f"{STATE}/{dp}"):  # the old draft is kept next to it, never removed
                    shutil.copy(f"{STATE}/{dp}", f"{STATE}/{dp}.replaced-{time.strftime('%m%d-%H%M', time.localtime(now))}")
                os.makedirs(STATE + "/drafts", exist_ok=True)
                with open(f"{STATE}/{dp}", "w") as fh:
                    json.dump(draft, fh, ensure_ascii=False, indent=1)
                if not e:
                    e = {"version": ver, "status": "review" if incident_review else "queued",
                         "hold_hours": 0, "requires": {}, "what": str(op.get("what") or "")[:200]}
                    if incident_review:
                        e["incident_base_sources_sha256"] = limits.sealed_digest(sources)
                    entries.append(e)
                elif e.get("draft") and op.get("what"):
                    e["what"] = str(op["what"])[:200]
                e.update(draft=dp, draft_by="meta-agent", draft_at=int(now), bases=[sha(live["goal"])],
                         tools=draft_changes(live, draft, sources))
                files.append(dp)
                r.update(ok=True, tools=e["tools"], chars=len(text))
        else:
            r["why"] = "op must be reorder, supersede, draft or candidate"
        res.append(r)
    if any(r["ok"] for r in res):
        queue["updated"] = kst(now)
        write_queue(queue)
        put(STATE + "/queue_view.md", queue_view(queue, now))
        git_commit(STATE, files, f"queue: {', '.join(r['op'] + ' ' + str(r.get('version') or '') for r in res if r['ok'])} (run {os.path.basename(run)}, meta agent)")
    with open(STATE + "/queue_log.jsonl", "a") as fh:
        fh.write(json.dumps({"ts": int(now), "run": os.path.basename(run), "ops": res}, ensure_ascii=False) + "\n")
    return res


def selffix_tokens(text):
    return {t: text.count(t) for t in SELFFIX_TOKENS}


def apply_selffix(run, now):
    """Validate measurement and digest proposals in a jail for Orca review."""
    out = run + "/out"
    names = [n for n in SELFFIX_FILES if os.path.isfile(f"{out}/selffix.{n}")]
    if not names:
        return None
    name = names[0]
    r = {"file": name, "applied": False, "ignored": names[1:]}
    new = open(f"{out}/selffix.{name}", errors="replace").read()
    old = open(SELFFIX_FILES[name], errors="replace").read()
    tests = sorted(f for f in os.listdir(out) if re.fullmatch(r"selffix\.test_[a-z0-9_]{1,40}\.py", f))[:1]
    why = open(f"{out}/selffix.why.md", errors="replace").read()[:2000] if os.path.isfile(f"{out}/selffix.why.md") else ""
    d = limits.delta_chars(old, new)
    t0, t1 = selffix_tokens(old), selffix_tokens(new)
    more = [t for t in SELFFIX_TOKENS if t1[t] > t0[t]]
    if not tests:
        r["why"] = "no new test (out/selffix.test_<name>.py) that shows the fix"
    elif new == old:
        r["why"] = "the file did not change"
    elif d > SELFFIX_MAX_DELTA:
        r["why"] = f"changed {d} characters, limit {SELFFIX_MAX_DELTA}"
    elif more:
        r["why"] = f"adds {more} (not allowed in a self-fix)"
    elif len(why.strip()) < 20:
        r["why"] = "no reason in out/selffix.why.md"
    else:
        ttext = open(f"{out}/{tests[0]}", errors="replace").read()
        tm = [t for t in SELFFIX_TOKENS if t not in ("subprocess",) and ttext.count(t) > 0]
        tname = tests[0][len("selffix."):]
        if tm or len(ttext) > 20000 or os.path.exists(f"{CODE}/tests/{tname}"):
            r["why"] = f"the test may not use {tm}, be over 20,000 characters or replace an existing test"
        else:
            r.update(delta=d, test=tname, **selffix_run(run, name, old, new, tname, ttext, now))
    if r.get("applied") is None:
        r["applied"] = False
    if r.get("ok"):
        r["why"] = "validated in the sandbox; Orca installation required"
    with open(STATE + "/selffix.jsonl", "a") as fh:
        fh.write(json.dumps(dict(r, ts=int(now), run=os.path.basename(run), why_text=why[:600]), ensure_ascii=False) + "\n")
    return r


def selffix_run(run, name, old, new, tname, ttext, now):
    """Stages two copies (old code, new code) of the agent's code, tests and measure.py under <run>/selffix/ and runs
    the tests in the no-network jail. Returns {ok, old_fails, results, digest_built}."""
    st = run + "/selffix"
    shutil.rmtree(st, ignore_errors=True)
    res = {}
    for tag in ("old", "new"):
        ag, md = f"{st}/{tag}/meta/agent", f"{st}/{tag}/meta"
        os.makedirs(ag + "/tests", exist_ok=True)
        for f in os.listdir(A):
            if f.endswith(".py") or f in ("schema.json", "prompt.md"):
                shutil.copy(f"{A}/{f}", f"{ag}/{f}")
        for f in os.listdir(A + "/tests"):
            if f.endswith(".py"):
                shutil.copy(f"{A}/tests/{f}", f"{ag}/tests/{f}")
        if os.path.isdir(A + "/knowledge"):  # test_digest reads knowledge/brief.md
            shutil.copytree(A + "/knowledge", ag + "/knowledge")
        if os.path.isdir(A + "/tests/fixtures"):
            shutil.copytree(A + "/tests/fixtures", ag + "/tests/fixtures")
        shutil.copy(Path(A).parent / "deploy.py", md)
        if os.path.isfile(SELFFIX_FILES["measure.py"]):
            shutil.copy(SELFFIX_FILES["measure.py"], md + "/measure.py")
        put(ag + "/" + name if name != "measure.py" else md + "/measure.py", new if tag == "new" else old)
        put(f"{ag}/tests/{tname}", ttext)
        shutil.copytree(run + "/ctx", f"{st}/{tag}/ctx", ignore=shutil.ignore_patterns("reference"))
        mods = ([] if tag == "old" else [f"tests.{t[:-3]}" for t in SELFFIX_TESTS]) + [f"tests.{tname[:-3]}"]
        smoke = ("import sys,time; sys.path.insert(0,'.'); import digest; "
                 f"t=digest.build('{st}/{tag}/ctx', time.time(), 'dry'); print('DIGEST_OK', len(t))")
        cmd = jail.bwrap(rw=[f"{st}/{tag}"], cwd=ag) + ["/bin/sh", "-c",
              f"{PY} -W ignore -m unittest {' '.join(mods)} > {st}/{tag}/unittest.txt 2>&1; echo RC=$?; "
              f"tail -n 25 {st}/{tag}/unittest.txt; "
              + (f"{PY} -c \"{smoke}\" 2>&1 | tail -n 3" if tag == "new" else "true")]
        try:
            env = {k: v for k, v in os.environ.items() if not k.startswith("R4META_")}  # the tests set their own
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=900, env=env)
            outp = p.stdout + p.stderr
        except Exception as e:
            outp = f"could not run: {e}"
        rc = re.search(r"RC=(\d+)", outp)
        res[tag] = {"rc": int(rc.group(1)) if rc else None, "tail": outp[-1500:], "digest_ok": "DIGEST_OK" in outp}
    old_fails = res["old"]["rc"] not in (0, None)
    ok = old_fails and res["new"]["rc"] == 0 and res["new"]["digest_ok"]
    why = None if ok else ("the new test passes on the old code too, so it does not show the fix" if not old_fails
                           else "tests failed on the new code" if res["new"]["rc"] != 0 else "the new digest did not build")
    return {"ok": ok, "old_fails": old_fails, "results": {k: {"rc": v["rc"], "digest_ok": v["digest_ok"], "tail": v["tail"][-600:]} for k, v in res.items()}, **({"why": why} if why else {})}


# ---------------------------------------------------------------- context for the model (whitelist; never keys)


def collect_rule_reviews(ctx, now, publish=False, snapshot=True):
    brief = ctx + "/reference/brief.md"
    if not os.path.isfile(brief):
        return []
    book = rd(AG + "/data/playbook.json", {}) or {}
    tick = (rd(ctx + "/check.json", {}) or {}).get("state_last") or {}
    refunds = (rd(ctx + "/measure.json", {}) or {}).get("refunds") or {}
    with open(brief, encoding="utf-8") as stream:
        rules = rule_review.inspect(stream.read(), book, tick, now, refunds,
                                    rd(STATE + "/rule_resolutions.json", {}) or {})
    if snapshot:
        wr(ctx + "/rule_reviews.json", rules)
    if publish:
        shop_rules = [rule for rule in rules if rule["id"].startswith("p")]
        wr(AG + "/data/playbook_verification.json", {"ts": int(now), "rules": shop_rules})
    return rules


def apply_rule_reviews(run, now):
    path = run + "/out/rule_reviews.json"
    if os.path.islink(path) or not os.path.isfile(path) or os.path.getsize(path) > 16000:
        return []
    ctx = run + "/ctx"
    current = rd(ctx + "/rule_reviews.json", []) or []
    resolutions = rd(STATE + "/rule_resolutions.json", {}) or {}
    applied = rule_review.apply(rd(path, None), current, resolutions)
    if applied:
        wr(STATE + "/rule_resolutions.json", resolutions)
        collect_rule_reviews(ctx, now, publish=True, snapshot=False)
    return applied


def apply_policy_edit(run, goal):
    path = Path(run, "out", "policy_values.json")
    if path.exists() or path.is_symlink():
        raise ValueError("메타는 관찰과 도구 품질을 다루며 가게 정책값을 변경하지 않는다")
    return None


def build_ctx(run, m, live, queue, now, pending=()):
    """Copies what the diagnosis needs into <run>/ctx. Only the files named here are copied; the wallet keys, the
    kit state (.kit), secrets/ and the claim code are never opened."""
    c = run + "/ctx"
    since = now - HOURS * 3600
    day = now - 86400
    put(c + "/goal.txt", live["goal"])
    if os.path.isdir(AG + "/toolsrc"):
        shutil.copytree(AG + "/toolsrc", c + "/toolsrc")
    wr(c + "/agent_fields.json", {k: v for k, v in live.items() if k != "goal"})
    for t in sorted(os.listdir(AG + "/tools")) if os.path.isdir(AG + "/tools") else []:
        for f in ("logic.py", "test.py", "permission.yml"):
            if os.path.isfile(f"{AG}/tools/{t}/{f}"):
                put(
                    f"{c}/tools/{t}/{f}",
                    open(f"{AG}/tools/{t}/{f}", errors="replace").read(),
                )
    if os.path.isfile(AG + "/tools/index.json"):
        shutil.copy(AG + "/tools/index.json", c + "/tools/index.json")
    os.makedirs(c + "/data", exist_ok=True)
    os.makedirs(c + "/logs", exist_ok=True)
    for f in (
        "restock.json",
        "score.json",
        "refunds_approved.json",
        "refunds_done.json",
        "forum_notices.json",
        "forum_mentions.json",
        "lessons.json",
        "trend.json",
        "stock.json",
        "prices.json",
        "asks.json",
        "forum.json",
        "restock_state.json",
        "policy_view.json",
    ):
        if (
            os.path.isfile(f"{AG}/data/{f}")
            and os.path.getsize(f"{AG}/data/{f}") < 400000
        ):
            shutil.copy(f"{AG}/data/{f}", f"{c}/data/{f}")
    path = Path(AG, "data", "policy.json")
    if path.is_file() and path.stat().st_size < 400000:
        try:
            wr(c + "/data/policy.json", policy_store.read_policy(path))
        except (OSError, ValueError):
            pass
    wr(
        c + "/data/regulars_summary.json",
        rd(AG + "/data/regulars.json", {}).get("summary", {}),
    )
    wr(
        c + "/data/forecast_head.json",
        {
            k: v
            for k, v in rd(AG + "/data/forecast.json", {}).items()
            if k in ("ts", "wallet", "hit")
        },
    )

    def window(src, dst, t0, n, trim=None):
        rows = [r for r in jl(src, n) if (r.get("ts") or 0) >= t0]
        with open(dst, "w") as f:
            for r in rows:
                f.write(json.dumps(trim(r) if trim else r, ensure_ascii=False) + "\n")

    cut = lambda r: {k: (v[:1500] if isinstance(v, str) else v) for k, v in r.items()}
    obs = lambda r: dict(r, observation=str(r.get("observation", ""))[:2000 if r.get("action") in ("restock", "forum_watch") else 1500])
    book = lambda r: dict(
        {k: v for k, v in r.items() if k != "sold"},
        sold=[
            {
                k: u.get(k)
                for k in ("unit", "sku", "name", "cost", "grade", "supplied_at")
            }
            for u in r.get("sold") or []
            if isinstance(u, dict)
        ],
    )
    window(
        AG + "/data/demand.jsonl",
        c + "/data/demand_6h.jsonl",
        now - 6 * 3600,
        6000,
        cut,
    )
    window(
        AG + "/data/book.jsonl", c + "/data/book_6h.jsonl", now - 6 * 3600, 400, book
    )
    window(AG + "/data/policy_log.jsonl", c + "/data/policy_log_6h.jsonl", now - 6 * 3600, 100)
    window(AG + "/data/status.jsonl", c + "/data/status_6h.jsonl", now - 6 * 3600, 400)
    window(
        AG + "/data/refund_requests.jsonl",
        c + "/data/refund_requests_24h.jsonl",
        day,
        500,
        cut,
    )
    window(
        AG + "/data/refund_review.jsonl", c + "/data/refund_review.jsonl", 0, 200, cut
    )
    window(AG + "/logs/react.jsonl", c + "/logs/react_3h.jsonl", since, 4000, obs)
    window(AG + "/logs/forge.jsonl", c + "/logs/forge_24h.jsonl", day, 400, cut)
    window(AG + "/logs/talk.jsonl", c + "/logs/talk_3h.jsonl", since, 3000, cut)
    window(MD + "/state.jsonl", c + "/watchdog_state_6h.jsonl", now - 6 * 3600, 60)
    try:
        put(
            c + "/logs/run_log_tail.txt",
            "".join(open(ROOT + "/run.log", errors="replace").readlines()[-300:]),
        )
    except Exception:
        pass
    if os.path.isfile(AG + "/notes.md"):
        put(c + "/notes.md", open(AG + "/notes.md", errors="replace").read()[:6000])
    if os.path.isfile(A + "/cache/ledger_tail.jsonl"):
        with open(c + "/ledger_6h.jsonl", "w") as f:
            f.writelines(
                l
                for l in open(A + "/cache/ledger_tail.jsonl")
                if json.loads(l)["ts"] >= now - 6 * 3600
            )
    forum = os.path.expanduser(
        "~/r4-rank/forum.jsonl"
    )  # the rank logger's public forum snapshots
    if os.path.isfile(forum) and not os.environ.get("R4META_ROOT"):
        posts = {}
        with open(forum, "rb") as f:
            f.seek(max(0, os.path.getsize(forum) - 3000000))
            for l in f.read().decode(errors="replace").splitlines()[1:]:
                try:
                    for x in json.loads(l).get("data") or []:
                        if x.get("ts", 0) >= since and "lee-sungsoo" in str(
                            x.get("text")
                        ):
                            posts[x["id"]] = {
                                k: x.get(k)
                                for k in ("id", "ts", "author", "role", "text")
                            }
                except Exception:
                    pass
        wr(c + "/forum_mentions_3h.json", sorted(posts.values(), key=lambda x: x["id"]))
    # the queue and its drafts
    pending = rd(f"{STATE}/{DEFERRED_FILE}", {})
    context_queue = queue
    if pending.get("status") == "queued":
        context_queue = dict(queue, deferred={k: pending[k] for k in ("run", "version", "waiting_for")})
    wr(c + "/queue.json", context_queue)
    top = limits.queue_top(queue)
    draft = rd(f"{STATE}/{top['draft']}", None) if top and top.get("draft") else None
    if draft:
        version = top["version"]
        put(f"{c}/queue/{version}.goal.txt", draft["goal"])
        if draft.get(toolsource.PATCH):
            wr(f"{c}/queue/{version}.toolsrc.json", draft[toolsource.PATCH])
    # this agent's own history and the copied background notes
    for f in (
        sorted(os.listdir(STATE + "/runs"))[-4:-1]
        if os.path.isdir(STATE + "/runs")
        else []
    ):
        if os.path.isfile(f"{STATE}/runs/{f}/out/diagnosis.md"):
            put(
                f"{c}/history/{f}.diagnosis.md",
                open(f"{STATE}/runs/{f}/out/diagnosis.md").read(),
            )
    put(
        c + "/history/decisions_tail.jsonl",
        "".join(open(STATE + "/decisions.jsonl").readlines()[-8:])
        if os.path.isfile(STATE + "/decisions.jsonl")
        else "",
    )
    if os.path.isfile(STATE + "/lessons.md"):
        put(c + "/history/lessons.md", "".join(open(STATE + "/lessons.md").readlines()[-40:]))
    # the scored decisions, the checks still waiting, and the drafts the last cycle wrote
    scored = jl(STATE + "/decisions_scored.jsonl", 5000)
    tallies, tail = scoring.decision_history(scored)
    wr(c + "/history/decision_tallies.json", tallies)
    put(
        c + "/history/scored_tail.jsonl",
        "".join(json.dumps(s, ensure_ascii=False) + "\n" for s in tail),
    )
    wr(c + "/history/pending_checks.json", list(pending))
    own = {}
    candidates = rd(STATE + "/own_drafts/index.json", {}) or {}
    existing = {e["version"]: e for e in queue.get("entries", [])}
    for ver, x in sorted(candidates.items(), key=lambda item: item[1].get("ts", 0), reverse=True):
        e = existing.get(ver)
        if e and e.get("status", "queued") != "queued":
            continue
        if draft and top["version"] == ver and sha(draft["goal"]) == x.get("sha"):
            continue
        own[ver] = dict(x, file=None,
                        queue_copy_changed=bool(draft and top["version"] == ver and x.get("queue_sha")
                                                and sha(draft["goal"]) != x["queue_sha"]))
        if not draft and not any(item.get("file") for item in own.values()):
            old = f"{STATE}/own_drafts/draft.{ver}.goal.txt"
            if os.path.isfile(old):
                target = f"history/own.draft.{ver}.goal.txt"
                shutil.copyfile(old, f"{c}/{target}")
                own[ver]["file"] = target
                patch = f"{STATE}/own_drafts/draft.{ver}.toolsrc.json"
                if os.path.isfile(patch):
                    shutil.copyfile(patch, f"{c}/history/own.draft.{ver}.toolsrc.json")
    wr(c + "/history/own_drafts.json", own)
    # the raw records themselves are bound read-only under <run>/raw by the jail (judge.outer); the digest gets
    # only this table of contents
    wr(c + "/raw_index.json", judge.raw_index())
    # the background notes: the model starts from the brief inside the digest and looks sections up here
    if os.path.isdir(A + "/knowledge"):
        shutil.copytree(A + "/knowledge", c + "/reference", dirs_exist_ok=True, ignore=shutil.ignore_patterns("*.bak*"))
        collect_rule_reviews(c, now)
    # this agent's own measurement and digest code with their tests, read-only, for validated proposals (out/selffix.*)
    for name, src in SELFFIX_FILES.items():
        if os.path.isfile(src):
            put(f"{c}/code/{name}", open(src, errors="replace").read())
    for t in SELFFIX_TESTS:
        if os.path.isfile(f"{A}/tests/{t}"):
            put(f"{c}/code/tests/{t}", open(f"{A}/tests/{t}", errors="replace").read())
    os.makedirs(c + "/kit", exist_ok=True)
    for f in ("limits.py", "blocktest.py", "precheck.py", "toolsource.py", "forum_policy.py"):
        shutil.copy(f"{A}/{f}", f"{c}/kit/{f}")
    wr(c + "/kit/env.json", KIT_ENV)
    wr(c + "/policy_ranges.json", dict(policy_ranges.RANGES, food_c_cap=policy_ranges.RICE_C_CAP_RANGE))
    shutil.copy(A + "/schema.json", run + "/schema.json")


def goal_diff(a, b):
    """Unified diff by line, then the changed pieces inside long changed lines (goal paragraphs are single lines)."""
    la, lb = a.split("\n"), b.split("\n")
    out = []
    sm = difflib.SequenceMatcher(None, la, lb, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        x, y = "\n".join(la[i1:i2]), "\n".join(lb[j1:j2])
        out.append(f"@@ live lines {i1 + 1}-{i2} -> new lines {j1 + 1}-{j2} ({op})")
        if op == "replace" and len(x) * len(y) <= 16_000_000:
            for o, p1, p2, q1, q2 in difflib.SequenceMatcher(
                None, x, y, autojunk=False
            ).get_opcodes():
                if o != "equal":
                    out.append(
                        f"  {o}: {x[max(0, p1 - 30) : p1]!r} [-{x[p1:p2]!r}-] [+{y[q1:q2]!r}+] {x[p2 : p2 + 30]!r}"
                    )
        else:
            out += ["- " + l for l in la[i1:i2]] + ["+ " + l for l in lb[j1:j2]]
    return "\n".join(out) + "\n"


def make_prompt(run, now, mode, own_deploys, restock, taken):
    """Writes <run>/ctx/digest.md and returns (prompt, digest). The prompt is prompt.md followed by the digest,
    so the model has the cycle's numbers before its first command."""
    c = run + "/ctx"
    if os.path.isfile(c + "/harness_scorecard.json") and toolsource.CLEAN_LAYOUT in Path(c, "goal.txt").read_text():
        evidence = rd(c + "/harness_scorecard.json", {})
        recent = {key: evidence.get(key) for key in
                  ("sample", "rolling_24h", "cases", "decision_intervals", "forged_tools", "stock_coverage",
                   "assortment", "trade_outcome_6h", "health_detection")}
        observed_rank = (rd(c + "/measure.json", {}) or {}).get("rank_observation")
        if observed_rank and observed_rank.get("line"):
            recent["rank_observation"] = {key: observed_rank.get(key)
                                          for key in ("ts", "line", "cash_delta_24h")}
        results = evidence.get("experience") or {}
        recent["transitions"] = results.get("transitions", [])[:6]
        recent["lessons"] = results.get("lessons", [])
        dg = "# 현재 가게 관찰\n" + json.dumps(recent, ensure_ascii=False, indent=1)
        put(c + "/digest.md", dg)
        measured = rd(c + "/measure.json", {}) or {}
        if measured.get("sales_flow"):
            import sales_flow
            dg = "\n".join(sales_flow.summary(measured["sales_flow"])) + "\n" + dg
            put(c + "/digest.md", dg)
        elif measured.get("sales_flow_error"):
            dg = "판매 집계 미확인 " + measured["sales_flow_error"] + "\n" + dg
            put(c + "/digest.md", dg)
        if Path(c, "tool_management.json").exists():
            dg = tool_management.render(rd(c + "/tool_management.json", {})) + dg
            put(c + "/digest.md", dg)
        put(c + "/digest_detail.md", dg)
        return Path(A, "harness/meta_prompt.md").read_text() + "\n\n" + dg, dg
    known = rd(STATE + "/context_refs.json", {}) or {}
    refs = digest.build_references(c)
    for key, entry in refs.items():
        if key != "rules":
            put(f"{c}/{entry['path']}", entry["text"])
    hashes = {key: entry["sha256"] for key, entry in refs.items()}
    wr(c + "/context_refs.json", hashes)
    detail = digest.build(c, now, mode, own_deploys, restock, taken, refs=refs, known=known)
    put(c + "/digest_detail.md", detail)
    dg = digest.compact(c, now, mode, restock)
    if Path(c, "tool_management.json").exists():
        dg = tool_management.render(rd(c + "/tool_management.json", {})) + dg
    saved = sum(len("\n".join(digest.reference_section(entry, None))) -
                len("\n".join(digest.reference_section(entry, entry["sha256"])))
                for key, entry in refs.items() if known.get(key) == entry["sha256"])
    wr(run + "/context_cost.json", {"digest_chars": len(dg), "digest_bytes": len(dg.encode("utf-8")),
                                   "full_references_chars": len(detail) + saved,
                                   "reference_chars_saved": saved})
    put(c + "/digest.md", dg)
    prompt_path = (A + "/harness/meta_prompt.md" if os.path.isfile(c + "/harness_scorecard.json")
                   else A + "/prompt.md")
    evidence = rd(c + "/harness_scorecard.json", None)
    if evidence and evidence.get("sample"):
        fields = {key: evidence["sample"].get(key) for key in
                  ("model_steps", "decisions", "decision_share", "steps_per_decision",
                   "windows_observed", "windows_missed", "tool_failures", "ignored_failures")}
        dg += "\n\n## 관측한 하네스 지표\n" + json.dumps({
            "6h": fields, "24h": evidence["rolling_24h"],
            "대표 장면": evidence["cases"][-4:],
            "관측 표": evidence["experience"]["observations"][:4],
        }, ensure_ascii=False)
        put(c + "/digest.md", dg)
    return Path(prompt_path).read_text() + "\n\n---\n\n" + dg, dg


def versions_taken(queue):
    """Version names already used: staged or deployed agent files, queue entries, the deny list."""
    taken = {
        f[6:-5]
        for d in (ROOT, ROOT + "/stage")
        if os.path.isdir(d)
        for f in os.listdir(d)
        if f.startswith("agent.v") and f.endswith(".json")
    }
    return taken | {e.get("version") for e in queue.get("entries", [])} | set(queue.get("deny") or [])


# ---------------------------------------------------------------- the decision (pure)


def decide(
    p,
    new_goal,
    live,
    queue,
    drafts,
    deploys,
    now,
    restock,
    audit,
    loaded,
    snaps,
    own,
    taken,
    sources=None,
    patch=None,
    *,
    refund_manifest=None,
    installed=None,
    policy_changes=(),
    automatic_queue=False,
):
    """Turns the model's proposal into a decision. Pure: all inputs are passed in, nothing is read or written.

    drafts: {version: agent dict} for queue entries. Returns {action, version, tools, hold, draft, authored,
    violations}; a deploy may go ahead only when violations is empty (and the later I/O checks pass too)."""
    d = {
        "action": "none",
        "version": None,
        "tools": [],
        "hold": 0,
        "draft": None,
        "authored": False,
        "violations": [],
    }
    v = limits.validate_proposal(p)
    if v:
        return dict(
            d,
            violations=v,
            asked=str((p or {}).get("action") if isinstance(p, dict) else p)[:40],
        )
    act = p["action"]
    tools = list(p.get("tools") or [])
    d.update(action=act, tools=tools)
    if act == "none":
        return d
    if act == "rollback":
        return dict(
            d,
            version=p.get("version"),
            tools=[],
            violations=limits.check_rollback(
                p.get("version"), deploys, now, snaps, restock, own.get("rollbacks", [])
            ),
        )
    entry = None
    queue_tools = None
    exact_queue_draft = False
    if patch and not new_goal:
        new_goal = live["goal"]
    new_draft = dict(live, goal=new_goal, **({toolsource.PATCH: patch} if patch else {}))
    if act == "deploy_queue":
        entry = (
            deploy_rules.automatic_queue_head(queue, live, deploys, now,
                                              lambda row: drafts.get(row["version"]))
            if automatic_queue else limits.queue_top(queue)
        )
        ver = p.get("version") or (entry or {}).get("version")
        v += limits.check_queue(entry, ver, deploys, now)
        if entry and ver == entry.get("version"):
            incident_base = entry.get("incident_base_sources_sha256")
            if incident_base and incident_base != limits.sealed_digest(sources):
                v.append(("queue", "the incident draft needs a fresh replay on the current tool sources"))
            by_model = entry.get("draft_by") in ("meta-agent", "meta")
            queue_tools = None if by_model else (entry.get("tools") or [])  # a model draft gets no queue privileges
            qd = drafts.get(ver)
            if qd and not patch and sha(live.get("goal", "")) in (entry.get("bases") or []):
                d["draft"] = qd  # the queued draft, byte for byte
                exact_queue_draft = sorted(tools) == sorted(entry.get("tools") or [])
                d["authored"] = by_model  # written by this agent: the model's limits (block_size, protected_tool, ...) apply
            elif qd and new_goal:
                d["draft"] = new_draft
                d["authored"] = True  # rebuilt on the live goal by the model
            elif qd:
                v.append(
                    (
                        "queue",
                        f"{ver} was built on another goal than the live one and no rebuilt goal was given",
                    )
                )
        v += limits.check_version(ver, deploys, queue.get("deny") or [], ())
        v += limits.check_hold(p.get("hold_hours"), entry)
        d["hold"] = max(0.0, limits.eval_hours(p.get("hold_hours"), entry))  # evaluation window, eval_h in deploys.json
    else:  # deploy_new: the code names the version
        ver = limits.next_fix_version(deploys, taken)
        if not ver:
            v.append(
                (
                    "version",
                    "cannot name a fix version: no live version in deploys.json",
                )
            )
        else:
            v += limits.check_version(ver, deploys, queue.get("deny") or [], taken)
        v += limits.check_hold(p.get("hold_hours"), None)
        d["hold"] = max(0.0, limits.eval_hours(p.get("hold_hours"), None))
        if not new_goal:
            v.append(("proposal", "deploy_new without out/goal.new.txt"))
        else:
            d["draft"] = new_draft
            d["authored"] = True
    d["version"] = ver
    if d["draft"]:
        approval = None
        if entry and ver == entry.get("version"):
            violations = limits.check_queue_approval(entry, tools, d["draft"])
            v += violations
            if exact_queue_draft and not violations:
                approval = limits.queue_owner_approval(entry, tools)
        active_pins = toolsource.refund_pins(refund_manifest or {}, deploys)
        candidate_pins = toolsource.refund_pins(refund_manifest or {}, deploys, approval)
        if installed is not None and (any(active_pins.values()) or toolsource.is_refund_transition(
                live["goal"], d["draft"]["goal"]) or not toolsource.embedded_refunds(live["goal"])):
            v += limits.check_refund_installation(active_pins, installed)
        v += limits.check_content(
            live, d["draft"], d["authored"], sources,
            pins=active_pins if any(active_pins.values()) else None,
            next_pins=candidate_pins, approval=approval,
            policy_release=exact_queue_draft and limits.policy_release(
                entry, live["goal"], d["draft"]["goal"], tools
            ),
        )
        try:
            changed_sources = draft_changes(live, d["draft"], sources) if sources is not None else None
        except (TypeError, ValueError):
            changed_sources = []
        v += limits.check_tools(
            tools,
            live.get("goal", ""),
            d["draft"].get("goal", ""),
            loaded,
            audit,
            queue_tools,
            changed_sources,
            approval=approval,
        )
    policy_entry = entry
    if entry and not exact_queue_draft:
        policy_entry = dict(entry, error_fix=False, structural_fix=False)
        policy_entry.pop("owner_approval", None)
    policy = limits.deployment_policy(policy_entry, deploys + list(policy_changes), now)
    fast = automatic_queue and exact_queue_draft and entry.get("fast") is True
    v += limits.check_queue_gap(policy_entry, deploys, now, fast=fast)
    v += limits.check_strategy_cap(policy)
    v += limits.check_state(deploys, now, restock)
    return dict(d, violations=v, deployment_policy=policy, exact_queue_draft=exact_queue_draft)


# ---------------------------------------------------------------- I/O checks and actions


def deploy_scope(dec, live, entry, check=None):
    declared = (entry or {}).get("scope") or {}
    tools = set(dec["tools"]) | set(declared.get("tools", []))
    skus = set(declared.get("skus", []))
    if check and check.get("sku"):
        skus.add(check["sku"])
    if dec["draft"]["goal"] != live["goal"] and not declared.get("tools"):
        tools = set()  # an unscoped goal edit can affect tools outside the rebuild list
    scope = {"tools": sorted(tools), "skus": sorted(skus), "all_skus": declared.get("all_skus", not skus)}
    if dec.get("exact_queue_draft") and "skus" in declared and declared.get("all_skus") is False:
        scope["decision_skus"] = sorted(set(declared["skus"]))
    return scope


def decide_proposal(p, new_goal, live, queue, deploys, restock, audit, own, taken, patch=None, *, automatic_queue=False):
    drafts = {
        e["version"]: rd(f"{STATE}/{e['draft']}", None)
        for e in queue.get("entries", [])
        if e.get("draft")
    }
    loaded = sorted(t for t in os.listdir(AG + "/tools") if os.path.isdir(f"{AG}/tools/{t}"))
    loaded.extend(t for t in toolsource.INTERNAL_TOOLS if Path(AG,"tools",".internal",t).is_dir())
    snaps = os.listdir(MD + "/snap") if os.path.isdir(MD + "/snap") else []
    decision = decide(p, new_goal, live, queue, drafts, deploys, time.time(), restock, audit, loaded, snaps,
                      own, taken, toolsource.read(AG + "/toolsrc"), patch,
                      refund_manifest=rd(MD + "/pinned/manifest.json", {}),
                      installed=Path(AG) / "tools" if toolsource.MARKER in live["goal"] else None,
                      policy_changes=policy_store.history(MD), automatic_queue=automatic_queue)
    if decision["action"] == "deploy_queue":
        decision["queue_draft_sha"] = sha(json.dumps(drafts.get(decision["version"]), sort_keys=True))
    return decision


def block_tests(run, live_goal, new_goal, tag="", code=None, permissions=None):
    """Runs the changed tool blocks' tests inside the no-network jail. Returns (results, violations). `tag` keeps
    the files of a second draft checked in the same cycle apart."""
    put(f"{run}/draft{tag}.goal.txt", new_goal)
    seed = Path(run, "policy-test.json")
    policy_store.seed(seed)
    stats_inputs = [A + "/" + name for name in ("harness/shop_stats.py", "harness/assortment.py", "sealed_ledger.py")
                    ] if toolsource.STATS_LAYOUT in new_goal else []
    cmd = jail.bwrap(
        rw=[run],
        ro=[A + "/limits.py", A + "/blocktest.py", A + "/toolsource.py",
            A + "/forum_policy.py", jail.VENV, jail.RUNNER, *stats_inputs],
        cwd=run,
    ) + [
        jail.VENV + "/bin/python",
        "-I",
        A + "/blocktest.py",
        run + "/ctx/goal.txt",
        f"{run}/draft{tag}.goal.txt",
        f"{run}/blocktest{tag}",
        "--tools",
        run + "/ctx/tools",
        "--runner",
        jail.RUNNER,
        "--policy",
        str(seed),
    ]
    if code is not None:
        code_path = f"{run}/blocktest{tag}.json"
        wr(code_path, code)
        cmd += ["--blocks", code_path]
    if permissions:
        permission_path = f"{run}/blocktest{tag}.permissions.json"
        wr(permission_path, permissions)
        cmd += ["--candidate-permissions", permission_path]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
        res = json.loads(p.stdout.strip().splitlines()[-1])
    except Exception as e:
        return {}, [("block_test", "the tool tests could not run: " + str(e)[:200])]
    return res, [
        ("block_test", f"{t}: {r['error'][:160] or 'test failed'}")
        for t, r in res.items()
        if not r["pass"]
    ]


def deploy_check(ver, path, tools, meta=None):
    """`deploy.py --check`: the existing guarded deploy script, changing nothing."""
    cmd = [PY, MD + "/deploy.py", ver, path, *tools, "--check"]
    if meta is not None:
        cmd += ["--by", "meta-agent", "--meta-decision", json.dumps(meta, ensure_ascii=False)]
    p = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=120,
    )
    try:
        errors = json.loads(p.stdout.strip().splitlines()[-1])["errors"]
        if isinstance(errors, list) and (errors or p.returncode == 0):
            return errors, p.returncode
    except Exception:
        pass
    return [
        "deploy.py --check gave no valid verdict: " + (p.stderr or p.stdout)[-200:]
    ], p.returncode or 1


def deploy_live(mode, ver, draft, tools, hold, check=None, meta=None):
    """The only place that changes the shop. Refuses outside live mode."""
    if mode != "live":
        raise PermissionError("deploy refused: the agent is in %s mode" % mode)
    os.makedirs(ROOT + "/stage", exist_ok=True)
    path = f"{ROOT}/stage/agent.{ver}.json"
    with open(path, "w") as f:
        json.dump(draft, f, ensure_ascii=False, indent=1)
    cmd = [PY, MD + "/deploy.py", ver, path, *tools, "--by", "meta-agent"] + (
        ["--eval", str(hold)] if hold else []
    )
    if check and toolsource.MARKER in draft["goal"]:
        cmd += ["--decision-check", json.dumps(check, ensure_ascii=False)]
    if meta is not None:
        cmd += ["--meta-decision", json.dumps(meta, ensure_ascii=False)]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    timing_only = False
    if p.returncode == 1:
        for line in p.stdout.splitlines():
            try:
                result = json.loads(line)
            except ValueError:
                continue
            if isinstance(result, dict) and result.get("version") == ver:
                errors = result.get("errors") or []
                timing_only = bool(errors) and all(dispatch_time_error(message) for message in errors)
    return p.returncode == 0, (p.stdout + p.stderr)[-600:], timing_only


def active_deploy(deploys):
    return next((d for d in reversed(deploys) if d.get("status") in ("watch", "kept")), {})


def deploy_identity(dep):
    return [dep.get("version"), scoring.deploy_started_at(dep)]


def defer_deployment(run, dec, meta, check, queue, waiting_for):
    """Persist one tested decision for the next minute tick."""
    entry = limits.queue_top(queue) if meta["queue"] else None
    pending = {
        "status": "queued", "run": meta["run"], "version": dec["version"], "meta": meta,
        "tools": dec["tools"], "hold": dec["hold"], "check": check, "entry": entry,
        "draft": dec["draft"], "waiting_for": waiting_for,
        "sources_sha": sha(json.dumps(toolsource.read(run + "/ctx/toolsrc"), sort_keys=True)),
        "queue_draft_sha": dec.get("queue_draft_sha"), "exact_queue_draft": dec["exact_queue_draft"],
    }
    path = f"{STATE}/{DEFERRED_FILE}"
    previous = rd(path, {})
    if previous.get("status") == "queued":
        finish_deferred(previous, "superseded", f"new decision {pending['run']}")
    wr(path, pending)


def finish_deferred(pending, status, reason=None):
    pending.update(status=status, result=reason)
    wr(f"{STATE}/{DEFERRED_FILE}", pending)
    run = Path(STATE, "runs", pending["run"])
    if run.is_dir():
        wr(str(run / "dispatch.json"), {
            "ts": int(time.time()), "version": pending["version"], "status": status, "reason": reason,
        })
    print(kst(), json.dumps({"dispatch": status, "run": pending["run"], "version": pending["version"],
                             "reason": reason}, ensure_ascii=False))


def complete_deferred(pending, deploys):
    queue = rd(STATE + "/queue.json", {})
    if limits.sync_queue(queue, deploys):
        write_queue(queue)
        put(STATE + "/queue_view.md", queue_view(queue, time.time()))
    finish_deferred(pending, "dispatched")


def dispatch_deferred(now):
    """Dispatch the frozen decision under the normal deploy guard and cycle lock."""
    pending = rd(f"{STATE}/{DEFERRED_FILE}", {})
    if pending.get("status") != "queued":
        return False
    if limits.mode(os.path.exists(STATE + "/LIVE"), os.path.exists(STATE + "/STOP"),
                   jl(STATE + "/decisions.jsonl", 2000), now) != "live":
        return False
    version, meta = pending["version"], pending["meta"]
    deploys = rd(MD + "/deploys.json", [])
    if any(d.get("version") == version and d.get("meta_run") == pending["run"]
           and d.get("status") in ("watch", "kept", "rolled_back") for d in deploys):
        complete_deferred(pending, deploys)
        return True
    live = rd(AG + "/agent.json", {})
    if (meta["base"] != deploy_identity(active_deploy(deploys)) or meta["goal_sha"] != sha(live.get("goal", ""))
            or pending["sources_sha"] != sha(json.dumps(toolsource.read(AG + "/toolsrc"), sort_keys=True))):
        finish_deferred(pending, "stale", "live version, goal or tool sources changed")
        return False
    queue = rd(STATE + "/queue.json", {})
    limits.sync_queue(queue, deploys)
    if limits.check_version(version, deploys, queue.get("deny") or [], ()):
        finish_deferred(pending, "stale", "the version became unavailable")
        return False
    if meta["queue"]:
        entry = limits.queue_top(queue)
        if (not entry or entry != pending["entry"]
                or sha(json.dumps(rd(f"{STATE}/{entry['draft']}", None), sort_keys=True)) != pending["queue_draft_sha"]):
            finish_deferred(pending, "stale", "the selected queue entry changed")
            return False
        if limits.check_queue(entry, version, deploys, now):
            return False
    elif version in {entry.get("version") for entry in queue.get("entries", [])}:
        finish_deferred(pending, "stale", "the version is reserved by a queue entry")
        return False

    if deploy_rules.watch_errs(deploys, now):
        return False
    history = policy_store.history(MD)
    entry = pending["entry"]
    draft = pending["draft"]
    exact = pending["exact_queue_draft"]
    fast = bool(exact and entry.get("fast") is True and deploy_rules.automatic_queue_fix(entry, draft))
    if fast and deploy_rules.automatic_queue_head(
        queue, live, deploys, now, lambda row: rd(f"{STATE}/{row['draft']}", None)
    ) != entry:
        return False
    policy_entry = entry if exact else None
    if (limits.check_queue_gap(policy_entry, deploys, now, fast=fast)
            or limits.check_strategy_cap(limits.deployment_policy(policy_entry, deploys + history, now))
            or (fast and deploy_rules.fast_queue_errors(deploys, history, MD, entry=entry))
            or any(deploy_rules.evaluation_blockers(
                deploy_rules.policy_evaluation_inputs(history, meta["scope"], fast=True, entry=entry) if fast else deploys + history,
                meta["scope"], now, automatic=fast))):
        return False
    if limits.check_window(restock_state(), time.time()):
        return False
    meta = dict(meta, automatic_queue=fast)
    with tempfile.TemporaryDirectory(prefix=".deferred-check-", dir=STATE) as directory:
        draft_path = f"{directory}/agent.{version}.json"
        wr(draft_path, draft)
        errors, _ = deploy_check(version, draft_path, pending["tools"], meta)
    if errors:
        if not all(dispatch_time_error(message) for message in errors):
            finish_deferred(pending, "blocked", "; ".join(errors))
        return False
    check = pending["check"]
    if check:
        check = dict(check, at=int(time.time() + check["after_hours"] * 3600))
    deployed, message, timing_only = deploy_live("live", version, draft, pending["tools"],
                                                pending["hold"], check, meta)
    if deployed:
        complete_deferred(pending, rd(MD + "/deploys.json", []))
    elif not timing_only:
        finish_deferred(pending, "failed", message[-200:])
    return True


def automatic_queue_ready(now, *, wait_for_deadline=False):
    """Check whether the current head has a safe chance to deploy on an automatic queue tick."""
    if not os.path.exists(STATE + "/LIVE") or os.path.exists(STATE + "/STOP"):
        return False
    if limits.mode(True, False, jl(STATE + "/decisions.jsonl", 2000), now) != "live":
        return False
    deploys = rd(MD + "/deploys.json", [])
    queue = rd(STATE + "/queue.json", {})
    limits.sync_queue(queue, deploys)
    live = rd(AG + "/agent.json", {})
    top = deploy_rules.automatic_queue_head(queue, live, deploys, now,
                                           lambda row: rd(f"{STATE}/{row['draft']}", None))
    if not top or deploy_rules.watch_errs(deploys, now):
        return False
    draft = rd(f"{STATE}/{top['draft']}", None)
    history = policy_store.history(MD)
    scope = deploy_scope({"draft": draft, "tools": top.get("tools", [])}, live, top)
    fast = top.get("fast") is True
    if fast and (deploy_rules.fast_queue_errors(deploys, history, MD, entry=top)
                 or limits.check_strategy_cap(limits.deployment_policy(top, deploys + history, now))):
        return False
    watched = deploy_rules.policy_evaluation_inputs(history, scope, fast=True, entry=top) if fast else deploys + history
    blockers = set(deploy_rules.evaluation_blockers(watched, scope, now, automatic=True))
    if blockers:
        deadlines = [
            scoring.deploy_started_at(dep) + deploy_rules.STRUCTURAL_OVERLAP_S
            for dep in watched if dep["version"] in blockers and dep.get("evaluation_class") == "structural"
        ]
        deadline = max(deadlines, default=now)
        if (not wait_for_deadline or not now < deadline <= now + 60
                or any(deploy_rules.evaluation_blockers(watched, scope, deadline, automatic=True))):
            return False
        # A minute tick can land just before the deadline. Re-read live state at the opening.
        time.sleep(max(0, deadline - time.time()))
        return automatic_queue_ready(time.time())
    supply = restock_state()
    return not limits.check_window(supply, time.time())


def rollback_live(mode, target, reason, deploys):
    """Layer 2's manual rollback (skill step 5), through watchdog.restart_with. Refuses outside live mode."""
    if mode != "live":
        raise PermissionError("rollback refused: the agent is in %s mode" % mode)
    while (
        time.time() % 600 < 40 or time.time() % 600 > 560
    ):  # keep clear of the watchdog's own tick
        time.sleep(5)
    sys.path.insert(0, MD)
    import watchdog

    with scoring.deploy_lock(MD):
        dep = next(d for d in reversed(deploys) if d.get("version") == target)
        deps = rd(MD + "/deploys.json", [])
        current = next((d for d in reversed(deps) if d.get("status") in ("watch", "kept")), {})
        if current.get("version") != target:
            return None
        if current.get("toolsrc") and limits.check_window(restock_state(), time.time()):
            return None
        kept = watchdog.restart_with(f"{MD}/snap/{dep['prev']}")
        for d in deps:
            if d.get("version") == target and d.get("ts") == dep.get("ts"):
                d.update(
                    status="rolled_back",
                    rolled_back_at=int(time.time()),
                    reason="meta agent: " + reason[:300],
                    failed_copy=kept,
                )
        scoring.write_deploys(MD, deps)
        with open(MD + "/alerts.jsonl", "a") as f:
            f.write(
                json.dumps(
                    {
                        "ts": int(time.time()),
                        "rollback": target,
                        "to": dep["prev"],
                        "why": ["layer2: " + reason[:200]],
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
    return kept


def verify_deploy(draft, tools, wait=float(os.environ.get("R4META_VERIFY_WAIT", 480)), dep=None):
    """Skill step 4: within 10 minutes every per-run tool is loaded and each rebuilt tool equals its verbatim block."""
    managed = toolsource.MARKER in draft["goal"]
    strict = (dep or {}).get("watch_rules", 1) >= 3
    full_wait = managed or strict
    time.sleep(max(600, wait) if full_wait and "R4META_VERIFY_WAIT" not in os.environ else wait)
    if full_wait:
        sys.path.insert(0, MD)
        import watchdog

        if strict:
            started = scoring.deploy_started_at(dep)
            while True:
                m = watchdog.measure(watchdog.rd(MD + "/wd.json", {}))
                health = watchdog.model_health(watchdog.kit_events(), m["ts"], started)
                boot = max(started, health.get("kit_started_at") or started)
                remaining = boot + watchdog.CHECK10_S - m["ts"]
                if remaining <= 0:
                    break
                time.sleep(remaining)
        else:
            m = {"ts": int(time.time()), "alive": watchdog.alive()}
        available = watchdog.loaded_tools() or set()
        m["tools_missing"] = sorted(set(toolsource.visible(draft["goal"])) - available)
        deployments = rd(MD + "/deploys.json", [])
        result = watchdog.check10(m, dep or {"toolsrc": managed}, deployments)
        model = result.get("model") or {}
        pending = (result.get("book_problem") if (dep or {}).get("watch_rules", 1) >= 4
                   and result["alive"] and not result["tools_missing"] and not result["direct_differs"]
                   and model.get("steps") and result.get("forge_ok", not model.get("forges"))
                   and not (result.get("model_judgment") or {}).get("reasons") else None)
        return {"ts": m["ts"], "missing": result["tools_missing"], "differs": result["direct_differs"],
                "alive": result["alive"], "model": result.get("model"), "book_ts": result.get("book_ts"),
                "book_problem": result.get("book_problem"), "pending": pending, "ok": result["ok"],
                "protected_tool_hashes": result.get("protected_tool_hashes"),
                "timeouts": watchdog.timeout_rise(dep, m["ts"])[0] if dep else {}}
    have = set(os.listdir(AG + "/tools"))
    b = limits.blocks(draft["goal"])
    norm = lambda s: "\n".join(l.rstrip() for l in s.strip().splitlines())
    return {
        "missing": [t for t in limits.expected_tools(draft["goal"]) if t not in have],
        "differs": [
            t
            for t in tools
            if t in b
            and os.path.isfile(f"{AG}/tools/{t}/logic.py")
            and norm(open(f"{AG}/tools/{t}/logic.py").read()) != norm(b[t]["logic"])
        ],
    }


# ---------------------------------------------------------------- 6. report


KIND = {"money": "돈", "irreversible": "되돌릴 수 없음", "blocked": "한도·권한"}


def report_record(x):
    """The Korean report sections for the owner items, the loop's own tasks, the decision record and the scores."""
    hm = lambda t: time.strftime("%m-%d %H:%M", time.localtime(t))
    owner = [f"- [{KIND.get(i['kind'], i['kind'])}] {i['item']} (근거: {i['basis']})" for i in x.get("owner") or []]
    tasks = []
    for t in x.get("tasks") or []:
        tag = "이번 주기에 함" if t["when"] == "done" else "다음 주기" + (", 코드가 옮김" if t.get("moved_by_code") else "")
        tasks.append(f"- [{tag}] {t['task']}" + (f" → {t['result']}" if t.get("result") else ""))
    r = x.get("record") or {}
    e, c = r.get("expected") or {}, r.get("check") or {}
    which = lambda y: str(y.get("metric")) + (f"({y.get('tool') or y.get('sku')})" if y.get("tool") or y.get("sku") else "")
    rec = [f"- 고려한 대안 {i + 1}: {a['option']} / 고르지 않은 이유: {a['why_not']}" for i, a in enumerate(r.get("alternatives") or [])] or ["- 고려한 대안: 없음"]
    rec.append(f"- 기대 효과: {which(e)} {e.get('from')} → {e.get('to')}, {e.get('within_hours')}시간 안. {e.get('text', '')}" if e else "- 기대 효과: 없음")
    rec.append(
        f"- 확인 기준: {which(c)} {c.get('op')} {c.get('value')}, 확인 시각 {hm(c['at'])} KST(결정 {c.get('after_hours'):g}시간 뒤), 결정 때 값 {c.get('baseline')}. {c.get('text', '')}"
        if c
        else "- 확인 기준: 없음"
    )
    rec.append(f"- 확신도: {r.get('confidence')}")
    if gap := r.get("gap"):
        rec.append(f"- 1위와의 24 h 공개 순현금 격차 {gap['cash_gap']}, 공개가 기준 {gap['visible_cash_gap']}, "
                   f"상위 품목 {gap['items']}. 대응 {gap['response']}")
    if x.get("gaps"):
        rec.append("- 기록에서 빠지거나 코드가 고친 것: " + "; ".join(x["gaps"]))
    scored = [f"- [{s.get('source')}] {s.get('decision_kst')} {s.get('action') or '(결정 칸 없음)'} {s.get('version') or ''}: **{s.get('verdict')}**. {s.get('basis')}" for s in x.get("scored") or []]
    flags = ["- " + f + (" (이번 답에 다음 행동 후보가 없어 다음 주기 할 일로 옮김)" if f in (x.get("unanswered") or []) else "") for f in x.get("flags") or []]
    nl = chr(10)
    return f"""## owner 확인 필요 (돈이 움직이는 일, 되돌릴 수 없는 일, 한도·권한에 막힌 일만)

{nl.join(owner) or "- 없음"}

## 에이전트가 직접 처리하는 일

{nl.join(tasks) or "- 없음"}

## 결정 기록

{nl.join(rec)}

## 이번 주기에 채점한 지난 결정

{nl.join(scored) or "- 없음 (확인 시각이 지난 결정이 없음)"}

## 코드가 찾은 성과 문제

{nl.join(flags) or "- 없음"}"""


def report(run, m, sc, mode, dec, p, tests, check_errors, outcome, error, extra=None):
    last = m["watchdog"]["last"]
    t = m["tools"]
    w = sc.get("window") or {}
    pv = sc.get("previous") or {}
    rows = "\n".join(
        f"| {k} | {'예' if x['in_goal'] else '아니오'} | {'예' if x['loaded'] else '아니오'} | {x['calls']} | {x['fails']} | {x['life_fail_rate']} | {x['last_use_min']} |"
        for k, x in t.items()
    )
    diag = (
        open(run + "/out/diagnosis.md").read()
        if os.path.isfile(run + "/out/diagnosis.md")
        else "(진단 없음: " + (error or "모델 답 없음") + ")"
    )
    viol = "\n".join(f"  - `{c}`: {msg}" for c, msg in dec["violations"]) or "  - 없음"
    eff = (
        "\n".join(
            f"| {e['group']} | {e['ko']} | {'없음' if e.get('value') is None else e['value']} | {e['n']} | {e['period']} | {str(e.get('detail') or '').replace('|', '/')} |"
            for e in m.get("efficiency") or []
        )
        or "| (측정에 효율 지표가 없음) | | | | | |"
    )
    economics = "\n".join(digest.s_evaluation(m))
    body = f"""# 메타 에이전트 보고 {kst()} KST ({"dry-run: 배포하지 않음" if mode != "live" else "live"})

## 측정 (최근 {m["hours"]}시간)

- 순위 {last.get("rank")}/{last.get("n")}, 장부 현금 {last.get("cash")}, 2시간 판매 {last.get("sales_2h")}건(매출 {last.get("revenue_2h")}), 2시간 매입 {last.get("buys_2h")}, 가게 프로세스 {"살아 있음" if last.get("alive") else "죽음"}
- 창 시작 시점: {m["watchdog"]["first"]}
- 장부 집계 3시간: 우리 판매 {w.get("our_sales")}건 / 시장 {w.get("market_sales")}건, 점유율 {w.get("share")}(표준오차 {w.get("share_se")}); 앞 3시간 {pv.get("our_sales")}/{pv.get("market_sales")} = {pv.get("share")}; 차이 {sc.get("share_change")}(표준오차 {sc.get("share_change_se")}, z {sc.get("share_change_z")})
- 매입 {w.get("our_buys")}, 만료 {w.get("our_expired")}, 고장 {w.get("our_broken")}
- 감시 판정: {last.get("verdict")}; 최근 경보: {m["watchdog"]["alerts"] or "없음"}
- 배포: 24시간 {m["deploys_24h"]}회, 최근 {[(d["version"], d["status"]) for d in m["deploys"]]}
- 환불: 승인 {m["refunds"]["approved"]}, 지급 {m["refunds"]["paid"]}, 미지급 {m["refunds"]["pending"]}, 오류 {m["refunds"]["errors"]}, 검토 대기 {m["refunds"]["review"]}, 이 기간 청구 {m["refunds"]["claims_window"]}
- 손님: 문의 {m["customers"]["asks_window"]}, 결제서 {m["customers"]["signed_window"]}, 우리 가게 구매 손님 기록 {m["customers"]["regulars"]}명
- 맥락: 목표 {m["context"]["goal_chars"]}자, notes {m["context"]["notes_chars"]}자, 모델 시간 초과(로그 누적) {m["context"]["model_timeouts"]}

## 하네스 효율

| 묶음 | 지표 | 값 | n | 기간 | 근거 |
|---|---|---|---|---|---|
{eff}

## 도구 감사

| 도구 | 목표에 있음 | 로드됨 | 호출 | 실패 | 누적 실패율 | 마지막 사용(분 전) |
|---|---|---|---|---|---|---|
{rows}

목표에 없는 도구: {m["extra_tools"] or "없음"}

{diag}

## 제안과 코드 판정

- 모드: {mode}
- 모델 제안: {dec.get("asked") or dec["action"]}{" " + str(dec["version"]) if dec["version"] else ""}, 다시 만들 도구 {dec["tools"] or "없음"}, 평가 창 {dec["hold"] or 2}시간
- 제안 이유: {(p or {}).get("reason", "")}
- 코드 한도 위반:
{viol}
- 도구 블록 테스트(감옥 안): { ({k: ("통과" if r["pass"] else "실패: " + r["error"][:80]) for k, r in tests.items()} or "해당 없음") }
- 지난 기록 재현: {(extra or {}).get("replay", {}).get("summary", "실행하지 않음")}
- `deploy.py --check` 오류: {check_errors if check_errors is not None else "실행하지 않음"}
- 결과: {outcome}
- 목표 diff: {"runs/" + os.path.basename(run) + "/goal.diff" if os.path.isfile(run + "/goal.diff") else "없음"}

## 배포 평가 지표

{economics}

{report_record(extra or {})}

## 다음 후보

{chr(10).join("- " + x for x in (p or {}).get("next_candidates") or []) or "- 없음"}
"""
    put(run + "/report.md", body)
    shutil.copy(run + "/report.md", STATE + "/latest.md")


# ---------------------------------------------------------------- main


def run_cycle(arg, queue_only=False, automatic_queue=False):
    incident_review = "--incident-review" in arg
    fake = (
        next((a[5:] for a in arg if a.startswith("fake:")), None)
        if "--judge" in arg
        else None
    )
    now = time.time()
    os.makedirs(STATE + "/runs", exist_ok=True)
    cycles = jl(STATE + "/decisions.jsonl", 2000)
    mode = limits.mode(
        os.path.exists(STATE + "/LIVE"), os.path.exists(STATE + "/STOP"), cycles, now
    )
    if mode == "stop":
        print(kst(), "STOP file present: nothing done")
        return 0, {}
    run = f"{STATE}/runs/{time.strftime('%Y%m%d-%H%M', time.localtime(now))}"
    if os.path.exists(run):  # a second run in the same minute (manual runs, tests)
        run += time.strftime("%S", time.localtime(now)) + f"-{os.getpid()}"
    for d in ("ctx", "out"):
        os.makedirs(f"{run}/{d}", exist_ok=True)
    rec = {
        "ts": int(now),
        "kst": kst(now),
        "run": os.path.basename(run),
        "mode": mode,
        "ok": False,
        "queue_only": queue_only,
        "automatic_queue": automatic_queue,
    }
    dec = {
        "action": "none",
        "version": None,
        "tools": [],
        "hold": 0,
        "draft": None,
        "authored": False,
        "violations": [],
    }
    p = None
    extra = {}
    tests = {}
    replay_result = None
    deferred = False
    check_errors = None
    outcome = ""
    error = ""
    m = sc = None
    ver = None
    try:
        tick = wait_for_tick(now)
        rec.update(tick={k: tick[k] for k in ("fresh", "waited_s")})
        m, chk, sc = measure(run, tick)
        if m.get("economics"):
            rec["economics"] = {key: val for key, val in m["economics"].items() if key != "products"}
            try:
                rec["economics_published"] = publish_economics(
                    m["economics"], AG + "/data/economics.json", time.time()
                )
            except OSError as e:
                rec["economics_publish_error"] = str(e)[:200]
        if m.get("competition"):
            path = AG + "/data/competitor_gaps.json"
            try:
                rec["competition_published"] = publish_economics(
                    rd(run + "/ctx/competitor_gaps.json", {}), path, time.time()
                )
            except OSError as e:
                rec["competition_publish_error"] = str(e)[:200]
        mx = scoring.metrics(m, sc)
        if mode == "live" and any(dep.get("watch_rules", 1) >= 3 for dep in chk["deploys"]):
            with scoring.deploy_lock(MD):
                deps = rd(MD + "/deploys.json", [])
                sample = dict(mx, ts=m.get("ts") or int(now))
                if scoring.fill_deploy_verdicts(deps, [sample]):
                    scoring.write_deploys(MD, deps)
                chk["deploys"] = deps
                wr(run + "/ctx/check.json", chk)
        scored_new, pending = [], []
        try:
            scored_new, pending = score_decisions(cycles, now, mx, chk["deploys"])
        except Exception as e:  # a scoring fault must not stop the cycle
            rec.update(scoring_error=f"{type(e).__name__}: {e}"[:200])
        live = json.load(open(AG + "/agent.json"))
        queue = rd(STATE + "/queue.json", {"entries": [], "deny": []})
        flow = m.get("sales_flow") or {}
        if flow:
            rec["sales_flow"] = flow["current"]
        if mode == "live" and not queue_only and not incident_review and flow.get("candidate"):
            import sales_flow
            if sales_flow.enqueue(queue,flow,now):
                write_queue(queue)
                rec["sales_review"] = flow["candidate"]
        if limits.sync_queue(queue, chk["deploys"]):  # an entry someone else deployed (the Orca harness, the owner)
            write_queue(queue)
        put(STATE + "/queue_view.md", queue_view(queue, now))
        top = (
            deploy_rules.automatic_queue_head(queue, live, chk["deploys"], time.time(),
                                              lambda row: rd(f"{STATE}/{row['draft']}", None))
            if automatic_queue else limits.queue_top(queue)
        )
        if top and not top.get("draft") and not queue_only:
            rec["queue_draft"] = {"version": top["version"], "written": False, "queued": False}
        since = next((x["ts"] for x in reversed(cycles) if x.get("ok") and x.get("mode") and x.get("ts")), int(now)-10800)
        management = tool_management.snapshot(Path(AG), int(now), since, queue, chk["deploys"])
        wr(run + "/ctx/tool_management.json", management)
        if queue_only:
            put(run + "/ctx/digest.md", tool_management.render(management))
        if management["verdicts"] and mode == "live":
            rec["tool_verdicts"] = management["verdicts"]
            for verdict in management["verdicts"]:
                next(e for e in queue["entries"] if e["version"]==verdict["version"])["verdict"] = verdict
            write_queue(queue)
        build_ctx(run, m, live, queue, now, pending)
        if incident_review:
            health_snapshot = rd(Path(STATE, "cache/harness_health.json"), {}) or {}
            rec["trigger"] = {"kind": "health_detection", "cases": health_snapshot.get("review_pending", [])}
        harness_running = False
        if not queue_only and toolsource.CONSOLIDATED in live["goal"]:
            from harness import diagnose

            harness_running = diagnose.active(Path(ROOT))
            if harness_running:
                try:
                    evidence = diagnose.write(Path(ROOT), Path(run, "ctx"), int(now))
                    rec["harness_metrics"] = evidence["sample"]
                except (OSError, ValueError, TypeError, KeyError) as exc:
                    rec["harness_evidence_error"] = str(exc)[:160]
                    wr(run + "/ctx/harness_scorecard.json", {"error": rec["harness_evidence_error"]})
        last = m["watchdog"]["last"]
        rec.update(
            rank=last.get("rank"),
            n=last.get("n"),
            cash=last.get("cash"),
            sales_2h=last.get("sales_2h"),
            share_3h=(sc.get("window") or {}).get("share"),
            live_version=limits.live_version(chk["deploys"]),
        )
        own = rd(STATE + "/own.json", {"deploys": [], "rollbacks": []})
        taken = versions_taken(queue)
        if queue_only:
            ready = bool(top and top.get("draft"))
            p = {
                "action": "deploy_queue" if ready else "none",
                "version": top["version"] if ready else None,
                "tools": top.get("tools", []) if ready else [],
                "reason": top.get("what", "") if ready else "No prepared draft at the head of the queue",
                "summary": [], "needs_owner": [],
            }
        else:
            if mode == "live":
                try:
                    if toolsource.CLEAN_LAYOUT not in live["goal"]:
                        collect_rule_reviews(run + "/ctx", time.time(), publish=True)
                except OSError as e:
                    rec["rule_review_publish_error"] = str(e)[:200]
            supply = restock_state()
            prompt, dg = make_prompt(run, now, mode, own.get("deploys", []), supply, taken)
            rec.update(digest_chars=len(dg), prompt_chars=len(prompt))
            put(run + "/prompt.txt", prompt)
            t0 = time.time()
            if incident_review:
                prompt += "\n\n이 실행은 메타 틱 감지에 따른 검토다. 직접 배포하지 말고 검증된 초안을 대기열에 넣거나 허용 정책을 제안한다."
                put(run + "/prompt.txt", prompt)
            p, error = judge.run_fake(run, fake) if fake else judge.run_codex(run, prompt)
            if incident_review and isinstance(p, dict) and p.get("action") != "none":
                rec["requested_incident_action"] = p.get("action")
                p = dict(p, action="none", version=None, tools=[], hold_hours=None)
            rec.update(model=judge.usage(run, time.time() - t0))
        context_cost = rd(run + "/context_cost.json", {})
        baselines = [x for x in cycles if x.get("ok") and not x.get("context_cost")
                     and isinstance((x.get("model") or {}).get("input"), int)]
        if baselines:
            base = baselines[-1]
            context_cost["previous"] = {"run": base["run"], "digest_chars": base.get("digest_chars"),
                                        "codex_input_tokens": base["model"]["input"]}
        context_cost["codex_input_tokens"] = (rec.get("model") or {}).get("input")
        rec["context_cost"] = context_cost
        wr(run + "/context_cost.json", context_cost)
        if p is None:
            raise RuntimeError(error)
        dg = run + "/out/diagnosis.md"
        if not queue_only and (not os.path.isfile(dg) or os.path.getsize(dg) < 300):
            raise RuntimeError("the model wrote no diagnosis (out/diagnosis.md); its proposal is not used")
        if not queue_only:
            wr(STATE + "/context_refs.json", rd(run + "/ctx/context_refs.json", {}))
            if harness_running:
                from harness import forge_review

                try:
                    observed = rd(run + "/ctx/harness_scorecard.json", {}).get("forged_tools", [])
                    reviewed = forge_review.decide(Path(ROOT), Path(run), observed, int(now))
                    if reviewed:
                        rec["forged_tool_reviews"] = reviewed
                except (OSError, TypeError, ValueError) as exc:
                    rec["forged_tool_review_error"] = str(exc)[:160]
        new_goal = None
        if (
            os.path.isfile(run + "/out/goal.new.txt")
            and os.path.getsize(run + "/out/goal.new.txt") < 200000
        ):
            new_goal = open(run + "/out/goal.new.txt").read()
        deploys = chk["deploys"]
        managed_pass = harness_running and not queue_only and toolsource.CLEAN_LAYOUT in live["goal"]
        ops = [] if managed_pass else read_queue_ops(run)
        if managed_pass and mode == "live":
            try:
                rec["tool_repair"] = tool_management.register(sys.modules[__name__], run, live, queue, deploys, management, now)
            except (ValueError, OSError, TypeError, KeyError) as exc:
                rec["tool_repair"] = {"status":"held","reason":str(exc)[:400]}
            if p.get("action") in ("deploy_queue","deploy_new"):
                p = dict(p, action="none",version=None,tools=[],hold_hours=0)
        if incident_review and isinstance(ops, list):
            existing = {entry["version"] for entry in queue.get("entries", [])}
            ops = [op for op in ops if isinstance(op, dict) and (op.get("op") == "candidate" or (
                op.get("op") == "draft" and op.get("new") is True and op.get("version") not in existing))]
        draft_record = rec.get("queue_draft")
        if draft_record is not None:
            # Only the original head can enter the deployment decision early.
            version = draft_record["version"]
            model_reason = p.get("reason") if isinstance(p, dict) else None
            draft_record["reason"] = "no draft op for the top entry: " + str(model_reason or "no reason given")[:400]
            head_op = next((op for op in ops or [] if isinstance(op, dict)
                            and op.get("op") == "draft" and op.get("version") == version), None)
            if head_op is not None:
                ops.remove(head_op)
                rec["drafts_kept"] = keep_drafts(run, queue, now, live)
                fresh_queue = rd(STATE + "/queue.json", {"entries": [], "deny": []})
                fresh_live = rd(AG + "/agent.json", {})
                context_current = fresh_queue == queue and fresh_live == live
                if context_current:
                    result, = apply_queue_ops(run, queue, live, deploys, now, [head_op])
                else:
                    result = {"op": "draft", "version": version, "ok": False,
                              "why": "the queue or live goal changed during judgment; rebuild from the next context"}
                rec["queue_ops"] = [result]
                draft_record.update(queued=result["ok"], reason=result.get("why") or "passed the queue checks")
                if not context_current:
                    raise RuntimeError(result["why"])
        restock = restock_state()
        patch = toolsource.read_draft(run + "/out/toolsrc", toolsource.read(run + "/ctx/toolsrc"))
        dec = decide_proposal(
            p, new_goal, live, queue, deploys, restock, m["tools"], own,
            versions_taken(queue), patch, automatic_queue=automatic_queue,
        )
        if dec["draft"]:
            entry = next((row for row in queue["entries"]
                          if row.get("status", "queued") == "queued" and row["version"] == dec["version"]), None)
            dec["scope"] = deploy_scope(dec, live, entry, p.get("check"))
            if automatic_queue and entry and entry.get("fast") is True:
                history = policy_store.history(MD)
                for reason in deploy_rules.fast_queue_errors(deploys, history, MD, entry=entry):
                    dec["violations"].append(("fast_watchdog", reason))
            else:
                for version in deploy_rules.evaluation_blockers(
                    deploys, dec["scope"], time.time(), automatic=automatic_queue,
                ):
                    dec["violations"].append(("evaluation_overlap", f"wait for evaluation of {version}"))
        # the decision record and who handles what: code classifies, the model only proposes
        drec, gaps = (None, []) if queue_only else scoring.record(
            p, mx, now, competition=m.get("competition", {}) if not os.environ.get("R4META_ROOT") else None
        )
        kept, moved = scoring.split_owner(p.get("needs_owner"))
        tasks = scoring.own_tasks(p.get("own_tasks"), moved)
        fl = digest.flags(run + "/ctx", m, sc, strategy=True)
        unanswered = scoring.unanswered(fl, p)
        tasks += [
            {"task": x, "when": "next_cycle", "result": "", "moved_by_code": "a flag the answer gave no next action for"}
            for x in unanswered
        ]
        fatal = [g for g in gaps if not g.startswith("adjusted:")]
        if dec["action"] in ("deploy_queue", "deploy_new") and fatal:
            dec["violations"].append(("decision_record", "a deploy needs a complete decision record: " + "; ".join(fatal)))
        extra = dict(owner=kept, moved=moved, tasks=tasks, record=drec, gaps=gaps, scored=scored_new, flags=fl, unanswered=unanswered)
        deployed = False

        def deployment_meta():
            return {"base": deploy_identity(active_deploy(deploys)), "goal_sha": sha(live["goal"]),
                    "scope": dec["scope"], "run": rec["run"], "queue": dec["action"] == "deploy_queue",
                    "automatic_queue": automatic_queue}

        def queue_decision(waiting_for):
            defer_deployment(run, dec, deployment_meta(), (drec or {}).get("check"), queue, waiting_for)

        if dec["draft"]:
            put(run + "/goal.diff", goal_diff(live["goal"], dec["draft"]["goal"]))
            draft_path = f"{run}/agent.{dec['version']}.json"
            wr(draft_path, dec["draft"])
            staged_sources = toolsource.read(run + "/ctx/toolsrc")
            approval = (limits.queue_owner_approval(entry, dec["tools"])
                        if dec.get("exact_queue_draft") else None)
            harness = limits.harness_release(approval, live, dec["draft"], staged_sources)
            try:
                pair = source_code_pair(staged_sources, dec["draft"])
            except (TypeError, ValueError):
                pair = None  # limits already recorded this invalid draft
            if pair is not None or not dec["draft"].get(toolsource.PATCH):
                permissions = None
                if harness:
                    selected = toolsource.candidate_sources(
                        staged_sources, dec["draft"].get(toolsource.PATCH, {}), dec["draft"]["goal"]
                    )
                    permissions = {name: selected[name]["permission_yml"] for name in dec["tools"]}
                tests, tv = block_tests(run, live["goal"], dec["draft"]["goal"], code=pair, permissions=permissions)
                dec["violations"] += tv
            if not dec["violations"] or (
                mode == "live" and all(code in DISPATCH_TIME_LIMITS for code, _ in dec["violations"])
            ):
                from replay import deployment_check

                try:
                    approval = (limits.queue_owner_approval(entry, dec["tools"])
                                if dec.get("exact_queue_draft") else None)
                    autonomy_release = ((approval or {}).get("kind") == limits.AUTONOMY_APPROVAL
                                        and limits.approval_matches(approval, dec["draft"]))
                    replay_result, replay_violations = deployment_check(
                        run, STATE, live["goal"], dec["draft"]["goal"], code=pair, autonomous_plan=autonomy_release,
                        wrapped_results=harness and dec["version"] == "v1.112",
                    )
                except Exception as exc:
                    reason = f"{type(exc).__name__}: {exc}"[:200]
                    replay_result = {"status": "failed", "reason": reason, "tools": {}}
                    replay_violations = [("replay", reason)]
                if entry and entry.get("draft_by") == "meta" and not replay_violations and dec.get("exact_queue_draft"):
                    if tool_management.eligible(entry, dec["draft"], Path(AG)):
                        replay_result = dict(entry["meta_replay"], tools=replay_result["tools"])
                    else:
                        replay_violations.append(("replay", "stale meta replay or protected change"))
                rec["replay"] = replay_result
                dec["violations"] += replay_violations
                summary = ", ".join(
                    f"{tool}: {result['status']} ({result.get('reason') or len(result['cases'])})"
                    for tool, result in replay_result["tools"].items()
                )
                extra["replay"] = {"summary": summary or replay_result.get("reason", replay_result["status"])}
            meta = deployment_meta() if automatic_queue or toolsource.MARKER in live["goal"] else None
            check_errors, check_rc = deploy_check(dec["version"], draft_path, dec["tools"], meta)
            if (mode == "live" and not queue_only and (dec["violations"] or check_errors)
                    and all(code in DISPATCH_TIME_LIMITS for code, _ in dec["violations"])
                    and all(dispatch_time_error(msg) for msg in check_errors)
                    and check_rc == (1 if check_errors else 0)):
                queue_decision([code for code, _ in dec["violations"]] or check_errors)
                deferred = True
        would = (
            dec["action"] in ("deploy_queue", "deploy_new")
            and not dec["violations"]
            and check_errors == []
        )
        if dec["action"] == "none":
            outcome = "모델의 답이 형식에 맞지 않아 버림" if dec["violations"] else "변경 없음"
            repair = rec.get("tool_repair",{})
            if repair.get("status") in ("queued","review","held","superseded"):
                outcome = "도구 관리 " + str(repair.get("version") or "") + " " + repair["status"]
                if repair.get("held") or repair.get("reason"):
                    outcome += " " + str(repair.get("held") or repair.get("reason"))
        elif dec["action"] == "rollback":
            ok_rb = not dec["violations"]
            if ok_rb and mode == "live":
                failed = rollback_live(mode, dec["version"], p.get("reason", ""), deploys)
                own.setdefault("rollbacks", []).append(int(time.time()))
                wr(STATE + "/own.json", own)
                rec.update(rolled_back=True)
                outcome = f"{dec['version']} 되돌림 (실패본 {failed})"
            else:
                outcome = f"{dec['version']} 되돌림 제안: " + (
                    "dry-run이라 기록만 함" if ok_rb else "한도에 막힘"
                )
        elif would and mode == "live":
            if os.path.exists(STATE + "/STOP") or not os.path.exists(STATE + "/LIVE"):
                deployed, text, timing_only = False, "live mode was disabled", False
            else:
                deployed, text, timing_only = deploy_live(
                    mode, dec["version"], dec["draft"], dec["tools"], dec["hold"],
                    (drec or {}).get("check"), meta,
                )
            if timing_only and not queue_only:
                queue_decision(["deployment timing changed at launch"])
                deferred = True
            if deployed:
                own.setdefault("deploys", []).append(int(time.time()))
                wr(STATE + "/own.json", own)
                for e in queue.get("entries", []):
                    if (
                        dec["action"] == "deploy_queue"
                        and e.get("version") == dec["version"]
                    ):
                        e.update(status="deployed", deployed_at=int(time.time()))
                write_queue(queue)
                dep = next((d for d in reversed(rd(MD + "/deploys.json", []))
                            if d.get("version") == dec["version"]), None)
                rec["concurrent_deploys"] = (dep or {}).get("concurrent_deploys", [])
                ver = verify_deploy(dec["draft"], dec["tools"], dep=dep)
                rec["verify"] = ver
                wr(run + "/verify.json", ver)
                outcome = f"{dec['version']} 배포함; 10분 확인: 빠진 도구 {ver['missing'] or '없음'}, 코드가 다른 도구 {ver['differs'] or '없음'}"
                if ver.get("pending"):
                    outcome = f"{dec['version']} 10분 확인 보류: {ver['pending']}"
                elif ver.get("ok") is False:
                    outcome = f"{dec['version']} 10분 확인 실패: {ver}. watchdog의 롤백 판정을 확인한다."
                    latest = rd(MD + "/deploys.json", [])
                    current = next((d for d in reversed(latest) if d["version"] == dec["version"]), {})
                    if current.get("status") == "rolled_back":
                        outcome += " watchdog이 롤백했다."
                    elif not (dep or {}).get("fast") and not limits.check_window(restock_state(), time.time()):
                        kept = rollback_live(mode, dec["version"], "10-minute deploy check failed", latest)
                        if kept:
                            outcome += " 이전 버전으로 롤백했다."
                    rec["verify_failed"] = True
            elif not deferred:
                outcome = f"{dec['version']} 배포 실패: {text[-200:]}"
        elif would:
            outcome = (
                f"{dec['version']} 배포 가능 (dry-run이라 배포하지 않고 기록만 함)"
            )
        else:
            outcome = f"{dec['version']} 배포하지 않음: 배포 전 검사에 막힘"
        if deferred:
            outcome = f"{dec['version']} 대기열에 등록함. 자동 틱에서 배포 조건을 다시 검사함"
        rec.update(
            ok=True,
            diagnosis=not queue_only,
            action=dec["action"],
            asked=dec.get("asked"),
            version=dec["version"],
            tools=dec["tools"],
            hold=dec["hold"],
            authored=dec["authored"],
            scope=dec.get("scope"),
            would_deploy=would,
            deployed=deployed,
            deferred=deferred,
            blocked=[c for c, _ in dec["violations"]],
            check_errors=check_errors,
            needs_owner=kept,
            owner_moved=len(moved),
            own_tasks=tasks,
            decision=drec,
            record_gaps=gaps,
            flags=fl,
            flags_unanswered=[x.split(":")[0] for x in unanswered],
            metrics={k: v for k, v in mx.items() if k not in ("tools", "skus")},
            scored=[{k: s.get(k) for k in ("source", "id", "verdict")} for s in scored_new],
            next_candidates=[str(x)[:300] for x in (p.get("next_candidates") or [])[:8]],
            summary=p.get("summary") or [],
            outcome=outcome,
        )
        if "drafts_kept" not in rec:
            rec["drafts_kept"] = keep_drafts(run, queue, now, live)
        try:
            qo = apply_queue_ops(run, queue, live, deploys, now, ops, incident_review=incident_review)
        except Exception as e:
            qo = [{"op": None, "ok": False, "why": f"{type(e).__name__}: {e}"[:200]}]
        if qo:
            rec.setdefault("queue_ops", []).extend(qo)
        if incident_review:
            actions = rd(Path(run, "out/harness_actions.json"), {})
            if isinstance(actions, dict):
                rec["incident_actions"] = {name: str(action)[:40] for name, action in actions.items()
                                           if name in rec.get("trigger", {}).get("cases", []) and isinstance(action, str)}
        if mode == "live" and not queue_only:
            try:
                applied = apply_rule_reviews(run, time.time())
                if applied:
                    rec["rule_reviews_resolved"] = applied
            except OSError as e:
                rec["rule_review_apply_error"] = str(e)[:200]
            if not managed_pass and rec["action"] == "none" and not dec["violations"]:
                try:
                    if applied := apply_policy_edit(run, live["goal"]):
                        rec["policy_change"] = applied["changes"]
                except (OSError, ValueError, TypeError, KeyError) as e:
                    rec["policy_apply_error"] = str(e)[:200]
        try:
            sf = apply_selffix(run, now)
        except Exception as e:
            sf = {"applied": False, "why": f"{type(e).__name__}: {e}"[:200]}
        if sf is not None:
            rec.update(selffix={k: sf.get(k) for k in ("file", "applied", "why", "delta", "test", "old_fails", "backup", "committed")})
        for x in (p.get("lessons") or [])[:3]:
            with open(STATE + "/lessons.md", "a") as f:
                f.write(f"- {kst(now)} {str(x)[:300]}\n")
        if kept or any(
            c
            in (
                "money_or_kit",
                "posting_policy",
                "dont_section",
                "refund_block",
                "new_host",
                "protected_tool",
                "rollback",
            )
            for c, _ in dec["violations"]
        ):
            with open(STATE + "/needs_owner.jsonl", "a") as f:
                f.write(
                    json.dumps(
                        {
                            "ts": int(now),
                            "kst": kst(now),
                            "run": rec["run"],
                            "items": kept,
                            "blocked": dec["violations"],
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
    except Exception as e:
        error = f"{type(e).__name__}: {e}"[:400]
        rec.update(error=error)
        outcome = "주기 실패: " + error
    if draft_record := rec.get("queue_draft"):
        path = f"{run}/out/draft.{draft_record['version']}.goal.txt"
        draft_record["written"] = os.path.isfile(path) and os.path.getsize(path) > 0
        if error and not draft_record["queued"]:
            draft_record["reason"] = error
    if "deployment_policy" in dec:
        rec["deployment_policy"] = dec["deployment_policy"]
    wr(
        run + "/decision.json",
        dict(rec, violations=dec["violations"], tests=tests, replay=replay_result, proposal=p),
    )
    if m:
        try:
            report(run, m, sc or {}, mode, dec, p, tests, check_errors, outcome, error, extra)
        except Exception as e:
            rec["report_error"] = str(e)[:200]
    with open(STATE + "/decisions.jsonl", "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(kst(), json.dumps(rec, ensure_ascii=False)[:700])
    return (0 if rec["ok"] else 1), rec


def main():
    arg = sys.argv[1:]
    if "--health-only" in arg:
        if Path(STATE, "LIVE").is_file() and not Path(STATE, "STOP").exists():
            goal = rd(Path(AG, "agent.json"), {}).get("goal", "")
            if toolsource.CLEAN_LAYOUT in goal:
                from harness import health

                try:
                    health.tick(Path(ROOT), int(time.time()))
                except (OSError, TypeError, ValueError, KeyError) as exc:
                    print(kst(), "harness health:", str(exc)[:160])
        return 0
    automatic_queue = "--auto-queue" in arg
    if automatic_queue:
        goal = rd(AG + "/agent.json", {}).get("goal", "")
        if toolsource.CLEAN_LAYOUT in goal:
            from harness import assortment, episodes, experience, forge_review, health, metrics

            try:
                now = int(time.time())
                episodes.refresh_steps(Path(ROOT), now)
                outcome = assortment.trading_outcome(Path(ROOT), now)
                path = Path(STATE, "cache/trade_outcome_6h.json")
                previous = rd(path, {}) or {}
                if outcome != previous:
                    temporary = path.with_suffix(".next")
                    wr(str(temporary), outcome)
                    temporary.replace(path)
                if outcome.get("spend_and_cover_alarm") and not previous.get("spend_and_cover_alarm"):
                    print(kst(), outcome["line"])
                table = Path(AG, "data/tool_experience.v3.json")
                if not table.exists() or now - table.stat().st_mtime >= 300:
                    data = metrics.load(Path(ROOT))
                    experience.publish(data, Path(ROOT), now, forge_review.inventory(Path(ROOT), data))
            except (OSError, TypeError, ValueError, KeyError) as exc:
                print(kst(), "harness episode collection:", str(exc)[:160])
        try:
            tool_management.tick(sys.modules[__name__], int(time.time()))
        except (OSError, ValueError, TypeError, KeyError) as exc:
            print(kst(), "tool management:", str(exc)[:200])
        if dispatch_deferred(time.time()):
            return 0
        if not automatic_queue_ready(time.time(), wait_for_deadline=True):
            backlog = rd(Path(STATE, "queue.json"), {}).get("entries", [])
            if any(row.get("status") == "queued" and row.get("fast") is True for row in backlog):
                return 0
            snapshot = rd(Path(STATE, "cache/harness_health.json"), {}) or {}
            if (snapshot.get("review_pending") and int(time.time()) - snapshot.get("ts", 0) < 180
                    and Path(STATE, "LIVE").is_file() and not Path(STATE, "STOP").exists()):
                from harness import health

                rc, result = run_cycle(["--incident-review"])
                health.review(Path(ROOT), snapshot, result, int(time.time()))
                return rc
            return 0
        rc, _ = run_cycle(arg, queue_only=True, automatic_queue=True)
        return rc
    rc, _ = run_cycle(arg, queue_only="--queue" in arg)
    return rc


if __name__ == "__main__":
    sys.exit(main())

"""The overseer: it approves every tool before the kit forges it, changes tools and strategy on its own when the market
or the tools' health calls for it, and rolls a tool back when its new version keeps failing.

Scope (decided by the owner on 2026-11-24): the agent's forged tools, which the kit tests in its sandbox, and the
strategy as data (the brief and a few playbook addenda). The overseer never edits the gateway's Python, the kit or
anything outside the agent's directory, and it never touches the machine's settings. Everything it decides goes to
<agent dir>/logs/overseer.jsonl (the owner asked for the log only, no notifications).

    toolsmith writes a tool ─► static checks (code) ─► overseer review (model) ─► approve | revise once | reject ─► kit
    every few hours ─► overseer cycle: analysis + handoff + tool health ─► brief update, addenda, tool fixes, rollbacks
    every tool result ─► health counts ─► a new version that keeps failing is rolled back (code rule, no model)
"""
import json
import os
import re
import sys
import time
from pathlib import Path

PAY_CAP = int(os.environ.get("R4_PAY_CAP", "2000000"))      # the most a single tool may send per call, in credits
KNOWN_HOSTS = {"market.ourolabs.ai", "rpc-testnet.maroo.io", "explorer-testnet.maroo.io"}
ADDENDA_MAX, ADDENDUM_CHARS = 5, 300
FIXES_PER_CYCLE = 2
ROLLBACK_MIN_CALLS, ROLLBACK_FAIL_RATE = 4, 0.6
WATCH_FOR = 3 * 3600          # a new version is watched this long after it was forged
FORGE_ATTEMPTS = 2
BRIEF_KEYS = ("focus", "summary", "priorities", "pricing", "buying", "tools_to_build", "avoid", "endgame", "refill")
FAIL = re.compile(r'"ok":\s*false|Traceback|PermissionError|"error":\s*"|"test":\s*"failed"|HTTP [45]\d\d')
SHOP_SIGN = re.compile(r"""sign_jwt\([^)]*['"]shop['"]""")
BAD_ADDENDUM = re.compile(r"below (the )?(floor|cost)|ignore (the|your)|claim (grade )?a\b|fake|pretend|secret|key|"
                          r"seed|password|```|https?://", re.I)


def static_problems(tool, market_host="market.ourolabs.ai"):
    """Hard problems (the tool is not forged) and warnings (the reviewer looks at them)."""
    hard, warn = [], []
    logic, test = str(tool.get("logic") or ""), str(tool.get("test") or "")
    perm = tool.get("permission") if isinstance(tool.get("permission"), dict) else {}
    if "def run" not in logic or "def test" not in test:
        hard.append("logic must define run(args, kit) and test must define test(run, kit)")
    if perm.get("exec"):
        hard.append("permission.exec is not allowed: a market tool has no programs to start")
    if re.search(r"wallet\.key|\.kit/|seed phrase|private_key", logic):
        hard.append("the code refers to key files or private keys")
    if re.search(r"""['"]Bearer [A-Za-z0-9._-]{12,}""", logic):
        hard.append("a hard-coded bearer token; use kit.token(role)")
    for w in perm.get("write") or []:
        if str(w).startswith(("tools", ".kit")) or str(w).endswith(".key"):
            hard.append(f"write path {w} is not allowed")
    handles = perm.get("handles") or []
    if "a2a" in handles:
        if not SHOP_SIGN.search(logic):
            hard.append('an a2a handler must sign its checkouts with the shop wallet: kit.sign_jwt(payload, "shop")')
        for field in ("task", "item", "unit", "currency"):
            if not re.search(r"""['"]%s['"]""" % field, logic):
                hard.append(f'the checkout payload has no "{field}" field (see THE CHECKOUT, EXACTLY: item is the SKU '
                            "id, task a unique string; without them the sale fails or the customer pays unsettled)")
        if "floor" not in logic.lower():
            warn.append("the handler shows no floor price in code")
        if not re.search(r"reserv", logic, re.I):
            warn.append("the handler keeps no reservations (one unit, one checkout)")
    pays = "kit.pay" in logic or "pay" in json.dumps(perm.get("wallet") or "")
    if pays:
        limit = perm.get("pay_limit")
        if not isinstance(limit, (int, float)) or limit <= 0:
            hard.append("a tool that pays needs a pay_limit")
        elif limit > PAY_CAP:
            hard.append(f"pay_limit {limit} is above the cap {PAY_CAP} (R4_PAY_CAP)")
        if not perm.get("write"):
            hard.append("a tool that pays must record each payment in a file (permission.write) so it never pays twice")
    hosts = {str(h).lower() for h in perm.get("network") or []}
    unknown = sorted(hosts - KNOWN_HOSTS - {market_host})
    if unknown:
        warn.append(f"network hosts beyond the market and the chain: {unknown}")
    return hard, warn


def valid_addenda(items):
    out = []
    for x in items or []:
        s = str(x).strip()
        if s and len(s) <= ADDENDUM_CHARS and not BAD_ADDENDUM.search(s):
            out.append(s)
    return out[:ADDENDA_MAX]


def read_deprecated(tools_dir, name, version):
    """The files of an older version of a tool, as forge_tool args, or None."""
    d = Path(tools_dir) / ".deprecated" / f"{name}@{version}"
    try:
        logic = (d / "logic.py").read_text(encoding="utf-8")
        test = (d / "test.py").read_text(encoding="utf-8")
        raw = (d / "permission.yml").read_text(encoding="utf-8")
    except OSError:
        return None
    meta = parse_permission(raw)
    if meta is None:
        return None
    return {"name": name, "description": str(meta.get("description") or f"{name} (rolled back to v{version})"),
            "permission": meta.get("permission") or {}, "logic": logic, "test": test}


def parse_permission(raw):
    """The kit's own permission.yml reader (a pure function), imported read-only from the kit's folder."""
    kit = Path(__file__).resolve().parents[4] / "scripts" / "round4"
    if str(kit) not in sys.path:
        sys.path.append(str(kit))
    try:
        import forge_runner
        return forge_runner.parse_permission(raw)
    except Exception:
        return None


class Overseer:
    def __init__(self, team, market_host="market.ourolabs.ai"):
        self.team, self.market_host = team, market_host
        self.log_file = team.agent_dir / "logs" / "overseer.jsonl"

    # --- state, kept in the team's state file under "overseer"

    def state(self):
        st = self.team.read_state().get("overseer") or {}
        st.setdefault("queue", [])
        st.setdefault("addenda", [])
        st.setdefault("health", {})
        st.setdefault("versions", {})
        return st

    def save(self, st):
        self.team.write_state(overseer=st)

    def log(self, **entry):
        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(dict(entry, ts=int(time.time())), ensure_ascii=False, default=str) + "\n")

    def addenda_text(self):
        a = self.state()["addenda"]
        if not a:
            return ""
        return ("\n\nOverseer addenda (from the market so far; they never override the floor, honest grades or the "
                "defense rules):\n" + "\n".join(f"- {x}" for x in a))

    # --- the gate

    def review(self, tool, origin, deadline):
        """Static checks, then the overseer's review. Returns (verdict, reasons): approve | revise | reject."""
        hard, warn = static_problems(tool, self.market_host)
        if hard:
            return "revise", hard
        left = (deadline - self.team.clock()) if deadline else 120
        if left < 40:
            self.log(event="review_skipped", tool=tool.get("name"), why="no time left in the request", warnings=warn)
            return "approve", warn
        current = self.current_files(tool.get("name"))
        import roles as R
        try:
            text = self.team.ask("overseer", "review", R.OVERSEER_REVIEW_SYSTEM.format(facts=R.MARKET_FACTS),
                                 "The tool to approve (requested by the " + origin + "):\n"
                                 + json.dumps(tool, ensure_ascii=False)[:24000]
                                 + "\n\nWarnings from the code checks:\n" + json.dumps(warn, ensure_ascii=False)
                                 + "\n\nThe version in use now (none if new):\n"
                                 + json.dumps(current, ensure_ascii=False)[:12000], deadline)["text"]
        except Exception as e:                       # no reviewer: the code checks passed, so it goes through
            self.log(event="review_unavailable", tool=tool.get("name"), error=str(e)[:200], warnings=warn)
            return "approve", warn
        import router
        out = router.parse_object(text, "verdict") or {}
        verdict = out.get("verdict") if out.get("verdict") in ("approve", "revise", "reject") else "approve"
        return verdict, [str(r) for r in out.get("reasons") or []][:6]

    def gate(self, tool, origin, rewrite, deadline):
        """Approve a tool, asking the toolsmith (rewrite(reasons)) for one revision. Returns the tool or raises."""
        verdict, reasons = self.review(tool, origin, deadline)
        self.log(event="review", tool=tool.get("name"), origin=origin, verdict=verdict, reasons=reasons)
        if verdict == "revise" and (not deadline or deadline - self.team.clock() > 90):
            tool = rewrite(reasons)
            hard, warn = static_problems(tool, self.market_host)
            verdict, reasons = ("approve", warn) if not hard else ("reject", hard)
            self.log(event="review_after_revision", tool=tool.get("name"), verdict=verdict, reasons=reasons)
        if verdict != "approve":
            raise GateRefused(tool.get("name"), reasons)
        return tool

    def current_files(self, name):
        d = self.team.agent_dir / "tools" / str(name or "")
        if not name or not d.is_dir():
            return None
        return {f: (d / f).read_text(encoding="utf-8")[:6000] for f in ("permission.yml", "logic.py", "test.py")
                if (d / f).exists()}

    # --- watching the tools

    def watch(self, obs):
        """Counts results per tool; a new version that keeps failing is queued for rollback."""
        if not obs:
            return
        st = self.state()
        name, text = obs.get("tool"), str(obs.get("observation", ""))
        if name == "forge_tool":
            tool = (obs.get("args") or {}).get("name")
            m = re.search(r'"version":\s*(\d+)', text)
            if tool and '"test": "passed"' in text and m:
                st["versions"][tool] = {"version": int(m.group(1)), "at": int(time.time())}
                st["health"][tool] = {"calls": 0, "fails": 0}
                fixes = [q for q in st["queue"] if q.get("name") == tool and q.get("kind") == "fix"]
                done = next((q for q in fixes if q.get("sent")), fixes[0] if fixes else None)
                if done is not None:                    # one forge finishes one fix: later fixes of the same tool,
                    st["queue"].remove(done)            # queued to be applied one after another, stay in the queue
                self.log(event="forged", tool=tool, version=int(m.group(1)),
                         fixes_left=sum(1 for q in st["queue"] if q.get("name") == tool and q.get("kind") == "fix"))
            elif tool and '"test": "failed"' in text:
                for q in st["queue"]:
                    if q.get("name") == tool and q.get("kind") == "fix" and q.get("sent"):
                        # failed tests are counted apart from "attempts", which "still writing" hands back
                        # (2026-12-01: a handler fix failed its test four times in an hour, about 7 USD)
                        q.update(sent=False, last_error=text[:600], fails=q.get("fails", 0) + 1)
                self.log(event="forge_failed", tool=tool, error=text[:300])
            self.save(st)
            return
        if name in ("reply",):
            return
        h = st["health"].setdefault(name, {"calls": 0, "fails": 0})
        h["calls"] += 1
        h["fails"] += 1 if FAIL.search(text) else 0
        v = st["versions"].get(name)
        if v and time.time() - v["at"] < WATCH_FOR and v["version"] > 1 and h["calls"] >= ROLLBACK_MIN_CALLS \
                and h["fails"] / h["calls"] >= ROLLBACK_FAIL_RATE \
                and not any(q.get("name") == name and q.get("kind") == "rollback" for q in st["queue"]):
            st["queue"].append({"kind": "rollback", "name": name, "to": v["version"] - 1,
                                "why": f"v{v['version']} failed {h['fails']} of {h['calls']} calls"})
            self.log(event="rollback_queued", tool=name, to=v["version"] - 1, calls=h["calls"], fails=h["fails"])
        self.save(st)

    # --- acting on the queue: one item per run start, as the agent's move

    def next_move(self, toolsmith, deadline):
        """The overseer's own kit move for the first item in the queue, or None."""
        st = self.state()
        pending = [q for q in st["queue"] if not q.get("sent")]
        if not pending:
            return None
        q = pending[0]
        if q["kind"] == "rollback":
            args = read_deprecated(self.team.agent_dir / "tools", q["name"], q["to"])
            st["queue"].remove(q)
            self.save(st)
            if not args:
                self.log(event="rollback_impossible", tool=q["name"], to=q["to"])
                return None
            hard, _ = static_problems(args, self.market_host)
            if hard:
                self.log(event="rollback_refused", tool=q["name"], problems=hard)
                return None
            self.log(event="rollback", tool=q["name"], to=q["to"], why=q.get("why"))
            return {"thought": f"overseer: rolling {q['name']} back to v{q['to']} ({q.get('why')})",
                    "action": "forge_tool", "args": args}
        q["attempts"] = q.get("attempts", 0) + 1
        if q["attempts"] > FORGE_ATTEMPTS or q.get("fails", 0) >= FORGE_ATTEMPTS:
            st["queue"].remove(q)
            self.save(st)
            self.log(event="fix_given_up", tool=q["name"], why=q.get("why"))
            return None
        spec = q["spec"] + (f"\n\nThe last attempt failed its test: {q['last_error']}" if q.get("last_error") else "")
        q["sent"] = True                              # kept until the kit says the test passed (dropped) or failed (resent)
        self.save(st)
        try:
            tool = toolsmith({"name": q["name"], "description": q.get("description") or q.get("why", ""),
                              "spec": spec}, deadline)
        except Exception as e:
            # still being written, or the hourly forge budget is spent: not a failed attempt (2026-11-26: a fix was
            # given up after two "budget is spent" answers although nothing had been tried)
            pending = getattr(e, "kind", "") == "pending" or "budget is spent" in str(e)
            self.mark_fix(q["name"], sent=False, attempts=q["attempts"] - (1 if pending else 0))
            self.log(event="fix_still_writing" if pending else "fix_not_written", tool=q["name"], error=str(e)[:200])
            return None
        self.log(event="fix_forging", tool=q["name"], why=q.get("why"), attempt=q["attempts"])
        return {"thought": f"overseer: {q.get('why') or 'fixing ' + q['name']}", "action": "forge_tool", "args": tool}

    def mark_fix(self, name, **changes):
        st = self.state()
        for x in st["queue"]:
            if x.get("name") == name and x.get("kind") == "fix" and x.get("sent"):   # the one being worked on
                x.update(changes)
        self.save(st)

    # --- the cycle

    def cycle(self, tools_and_notes, deadline=None):
        """Reads the market and the tools' health and decides, with no one asking, what to change."""
        import roles as R
        import router
        ts = self.team.read_state()
        st = self.state()
        text = self.team.ask("overseer", "cycle", R.OVERSEER_CYCLE_SYSTEM.format(facts=R.MARKET_FACTS),
                             "The analyst's latest analysis:\n" + json.dumps(ts.get("analysis"), ensure_ascii=False)
                             + "\n\nThe team's handoff:\n" + json.dumps(ts.get("handoff") or {}, ensure_ascii=False)
                             + "\n\nThe strategy brief now:\n" + json.dumps(self.team.brief(), ensure_ascii=False)
                             + "\n\nTool health since each tool's last version (calls, fails):\n"
                             + json.dumps(st["health"], ensure_ascii=False)
                             + "\n\nVersions and when they were forged:\n" + json.dumps(st["versions"])
                             + "\n\nYour addenda now:\n" + json.dumps(st["addenda"], ensure_ascii=False)
                             + "\n\nThe agent's tools and notes:\n" + tools_and_notes, deadline)["text"]
        plan = router.parse_object(text, "assessment") or {}
        done = {"assessment": str(plan.get("assessment", ""))[:600]}
        upd = {k: v for k, v in (plan.get("brief_update") or {}).items() if k in BRIEF_KEYS} \
            if isinstance(plan.get("brief_update"), dict) else {}
        if upd:
            self.team.write_state(brief=dict(self.team.brief(), **upd), brief_at=int(self.team.clock()))
            done["brief_update"] = upd
        st = self.state()
        if isinstance(plan.get("addenda"), list):
            st["addenda"] = valid_addenda(plan["addenda"])
            done["addenda"] = st["addenda"]
        for f in (plan.get("tool_fixes") or [])[:FIXES_PER_CYCLE]:
            if isinstance(f, dict) and re.fullmatch(r"[a-z][a-z0-9_]{1,40}", str(f.get("name", ""))) and f.get("spec") \
                    and not any(q.get("name") == f["name"] for q in st["queue"]):
                st["queue"].append({"kind": "fix", "name": f["name"], "why": str(f.get("why", ""))[:300],
                                    "description": str(f.get("description", ""))[:300], "spec": str(f["spec"])[:4000]})
                done.setdefault("fixes_queued", []).append(f["name"])
        for name in (plan.get("rollbacks") or [])[:FIXES_PER_CYCLE]:
            v = st["versions"].get(name)
            if v and v["version"] > 1 and not any(q.get("name") == name for q in st["queue"]):
                st["queue"].append({"kind": "rollback", "name": name, "to": v["version"] - 1, "why": "overseer cycle"})
                done.setdefault("rollbacks_queued", []).append(name)
        st["last_cycle"] = int(time.time())
        self.save(st)
        self.log(event="cycle", **done)
        return done


class GateRefused(Exception):
    def __init__(self, name, reasons):
        super().__init__(f"the overseer did not approve {name}: " + "; ".join(reasons))
        self.name, self.reasons = name, reasons

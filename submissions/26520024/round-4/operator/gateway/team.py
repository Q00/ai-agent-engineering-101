"""The team: one kit completion in, one kit move out.

    kit messages ─► router.pick_executor ─► seller | buyer (Haiku) ─► a move
                                                 │ consult ─► analyst | strategist (Opus) ─► answer, back to the executor
                                                 │ forge_tool ─► toolsmith (Opus) writes logic.py and test.py
    run start ─► (background) analyst reads the market journal ─► strategist writes the brief ─► every executor prompt

Token economy (the round runs for two weeks):
  - An executor keeps one CLI session per kit run: each step sends only the kit messages it has not seen, and the CLI
    reads the rest of the run from the prompt cache. Without it every step rewrote the whole run into the cache.
  - System prompts stay byte-identical while their inputs do not change, so they are read from the cache too.
  - budget.py sets a mode from the day's spend: how often Opus runs, whether consults are open, how often the
    toolsmith writes, and whether an idle run may skip the model.
Every subagent call is one line in <agent dir>/logs/subagents.jsonl, with its tokens and cost.
"""
import hashlib
import json
import os
import re
import sys
import threading
import time
import urllib.request
import uuid
from collections import Counter
from pathlib import Path

import claude_cli
import compact
import patching
import overseer as O
import roles as R
import router
from budget import Budget

REQUEST_BUDGET = 165          # seconds; the kit gives up on a completion after 180
JOURNAL_KEEP = 200
ANALYST_READS = 40
RAW_FOR_ANALYST = 5        # newest raw results the analyst sees beside the handoff
CURATE_MAX = 30            # new results one curator call merges
SESSION_CHARS = 200_000       # a session that has taken in this much starts over (the run is unusually long)
SESSIONS_KEPT = 12
IDLE_SLEEP = 900
FORGE_BUDGET = 2400           # seconds the toolsmith and the overseer get for one tool; they work in the background,
FORGE_WAIT_MARGIN = 40        # because a large tool takes longer than one kit completion (165 s)


PILOT_PLAN_FROM = 420         # seconds before a restock window: re-score the buy plan if it is stale
PILOT_BUY_FROM = 80           # seconds before the window: call stock_buy, which waits for the open itself
PLAN_FRESH = 900              # a plan older than this is re-made before the window
PLAN_USABLE = 2 * 3600        # a plan older than this is not bought
WAITING_TIMEOUTS = (22, 18, 15)   # seconds per model while a customer waits: the kit answers "busy" for us after 80 s.
                                  # Measured 2026-11-26: Opus 4.5 s + 8.1 s for the two moves on the real prompt; the
                                  # one late answer that day was a single call that hung for its whole 75 s timeout.
CUSTOMER_MODEL = os.environ.get("R4_CUSTOMER_MODEL", claude_cli.OPUS)   # who answers a waiting customer ("" = the seller's own)
NOTICE_EVERY = int(os.environ.get("R4_NOTICE_EVERY", "305"))    # the market lets a shop post every 300 s
EXEC_EVERY = 20 * 60          # between notices the executors still get a turn of their own this often
PRICE_AT_START = os.environ.get("R4_PRICE_AT_START", "1") == "1"   # rebuild prices.json once after a start
PAYS_WELL = 3000                   # a crowded refill item that still leaves this much a unit is bought two a window
REFILL_CAP = 40000                 # credits the refill pilot may order in one window (cost taken as 55% of list)
REFILL_MAX_KEEP = 4                # units of one SKU the refill pilot keeps at most
CALL_FRESH = 2 * 3600              # a strategist's refill call older than this is not acted on
PILOT_AUTOPLAN = os.environ.get("R4_PILOT_AUTOPLAN", "0") == "1"   # off since 2026-11-26: buy_plan's wide list is
                                                                   # against the narrow strategy; the buyer writes
                                                                   # the plan with plan_set when the brief says buy


class StillWriting(claude_cli.ModelError):
    kind = "pending"
SESSION_FILES_KEEP = 24 * 3600   # executor session files older than this are deleted


def without_thoughts(text):
    """The kit's text for the strategy squad, without the kit's "thought" format or the executors' thoughts. The
    models' safeguards read a prompt full of {"thought": "<your reasoning>"} as a request to print reasoning
    (reasoning_extraction): on 2026-11-24 Opus, Sonnet and Haiku all refused to write the a2a handler for it."""
    text = re.sub(r'"thought":\s*"(?:[^"\\]|\\.)*",?\s*', "", text)
    return text.replace("<your reasoning>", "...").replace("thought", "note").replace("reasoning", "notes")


def strategist_view(handoff):
    """The strategist plans from how things stand and what is open; the analysis already covers the action history."""
    return {"as_of": handoff.get("as_of"), "state": handoff.get("state"), "issues": handoff.get("issues"),
            "recent_actions": (handoff.get("actions") or [])[-5:]}


def as_notes(text):
    """The same text with the kit's "thought" wording turned into "note", for the executors. The kit's format asks
    for {"thought": "<your reasoning>"} at every step and a run's history is full of such thoughts; the models'
    safeguards read that as a request to print reasoning (reasoning_extraction). On 2026-11-25/26 they refused 80-95%
    of the seller's and buyer's moves for hours (12:00-15:00 on the 26th: 20 moves made, 417 refused), so the agent
    could hardly act. An executor now writes a short "note" (what the move does); the gateway hands it to the kit as
    the "thought" the kit's format wants."""
    text = text.replace("<your reasoning>", "<one short line: what this move does>")
    text = re.sub(r"\b[Tt]hought(s?)\b", lambda m: "note" + m.group(1), text)
    return re.sub(r"\b[Rr]easoning\b", "notes", text)


EXECUTORS = ("seller", "buyer")


class Team:
    def __init__(self, agent_dir, state_dir, call=claude_cli.call, clock=time.time, budget=None, market_clock=None,
                 books=None):
        self.agent_dir, self.state = Path(agent_dir), Path(state_dir)
        self.state.mkdir(parents=True, exist_ok=True)
        (self.agent_dir / "logs").mkdir(parents=True, exist_ok=True)
        self.call, self.clock = call, clock
        self.market_clock = market_clock                   # clock.MarketClock: the market's time (no model, no settings)
        self.books = books                                 # books.Books: our sales and the market's prices, from the ledger
        self.budget = budget or Budget(self.state / "usage.json", clock=clock)
        self.lock, self.refreshing = threading.Lock(), threading.Lock()
        self.brief_file, self.journal_file = self.state / "brief.json", self.state / "journal.jsonl"
        self.workdir = self.state / "cli"                  # where executor sessions live (the CLI keys them by folder)
        self.sessions = {}                                 # (run key, role) -> {sid, sent, system, chars}
        self.last_real_run = 0.0
        self.req = 0
        self.overseer = O.Overseer(self)
        self.overseeing = threading.Lock()
        self.writing, self.wlock = {}, threading.Lock()    # tool name -> a forge being written in the background
        self.notes = []                                    # things the next executor prompt must say
        self.session_cost = {}                             # CLI session id -> its total cost at the last call
        self.pilot = {}                                    # the window pilot: which window it planned and bought for
        self.last_exec = 0.0                               # when an executor last chose a move itself
        self.seen_waiting = {}                             # message id -> when the gateway first saw it waiting
        self.window, self.fetch_restock = None, None       # the restock window (market time); a test's own fetcher

    # --- state

    def read_state(self):
        try:
            return json.loads(self.brief_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def write_state(self, **changes):
        with self.lock:
            s = self.read_state()
            s.update(changes)
            tmp = self.brief_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(self.brief_file)

    def brief(self):
        return self.read_state().get("brief") or R.DEFAULT_BRIEF

    def journal(self, n=ANALYST_READS):
        try:
            lines = self.journal_file.read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        return [json.loads(x) for x in lines[-n:] if x.strip()]

    def add_journal(self, entry):
        with self.lock:
            lines = []
            if self.journal_file.exists():
                lines = self.journal_file.read_text(encoding="utf-8").splitlines()
            seq = (json.loads(lines[-1]).get("seq", 0) + 1) if lines else 1
            lines.append(json.dumps(dict(entry, ts=int(self.clock()), seq=seq), ensure_ascii=False))
            self.journal_file.write_text("\n".join(lines[-JOURNAL_KEEP:]) + "\n", encoding="utf-8")

    def log(self, **entry):
        with self.lock, open(self.agent_dir / "logs" / "subagents.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(dict(entry, ts=int(self.clock())), ensure_ascii=False, default=str) + "\n")

    # --- one subagent call, with its fallback model, the request's time budget and the day's token budget

    def ask(self, role_name, purpose, system, prompt, deadline=None, session=None, prefer=None):
        """session: {"sid": ..., "new": bool} to run inside an executor's CLI session. prefer: a model to try first
        for this one call (the seller answering a waiting customer)."""
        role = R.ROLES[role_name]
        if role_name in EXECUTORS:                     # no "thought"/"reasoning" wording reaches an executor
            system, prompt = as_notes(system), as_notes(prompt)
        pol = self.budget.policy()
        fb = role.fallback if isinstance(role.fallback, (list, tuple)) else [role.fallback]
        models = [role.model] + [m for m in fb if m and m != role.model]
        if prefer:
            models = [prefer] + [m for m in models if m != prefer]
        if not pol["opus"]:
            models = [m for m in models if "opus" not in m] or [claude_cli.HAIKU]
            if role.squad == "execution":              # the day's budget is spent: the executors drop to Haiku
                models = [claude_cli.HAIKU]
        last = None
        for i, model in enumerate(models):
            left = (deadline - self.clock()) if deadline else role.timeout
            timeout = min(role.timeout, left - 5)
            if prefer:                                 # a customer is waiting: a stuck call must give way at once
                timeout = min(timeout, WAITING_TIMEOUTS[min(i, len(WAITING_TIMEOUTS) - 1)])
            if timeout < 10:
                last = claude_cli.Timeout("no time left in this request")
                break
            effort = role.effort if model in (role.model, prefer) else None
            if "opus" in model and pol["opus_effort"]:
                effort = pol["opus_effort"]
            kw = {}
            if session and i == 0:
                kw = {"workdir": self.workdir, ("session_id" if session["new"] else "resume"): session["sid"]}
            try:
                out = self.call(model, system, prompt, timeout=timeout, effort=effort, **kw)
            except claude_cli.ModelError as e:
                self.log(req=self.req, role=role_name, purpose=purpose, model=model, ok=False, error=e.kind,
                         detail=str(e)[:300], session=bool(kw))
                last = e
                continue
            u = out.get("usage") or {}
            cost = out.get("cost_usd")
            if kw and cost is not None:                # in a session the CLI reports the session's total so far:
                sid = session["sid"]                   # count only what this call added (2026-11-24: every executor
                cost, self.session_cost[sid] = max(0.0, cost - self.session_cost.get(sid, 0.0)), cost   # step was
                out["cost_usd"] = cost                 # counted again and again, and the day's budget ran out early)
            self.budget.add(model, u, cost)
            self.log(req=self.req, role=role_name, purpose=purpose, model=model, ok=True, ms=out.get("ms"),
                     cost_usd=out.get("cost_usd"), fallback=i > 0, session=bool(kw),
                     tokens={"in": u.get("input_tokens"), "out": u.get("output_tokens"),
                             "cache_write": u.get("cache_creation_input_tokens"),
                             "cache_read": u.get("cache_read_input_tokens")},
                     mode=self.budget.mode(), text=out["text"][:300])
            out["fresh_session"] = not kw and bool(session)
            return out
        raise last or claude_cli.ModelError("no model answered")

    # --- the strategy squad

    def context_of(self, messages):
        body = [m for m in messages if m.get("role") == "user"]
        return str(body[0].get("content")) if body else ""

    def curate(self, deadline=None):
        """curator (Haiku): the new journal entries, cut down in code, merged into the handoff (state, actions, issues).
        If the curator fails, the entries go in as plain actions, so nothing is lost."""
        st = self.read_state()
        handoff = st.get("handoff") or {}
        new = [e for e in self.journal(JOURNAL_KEEP) if e.get("seq", 0) > st.get("curated_seq", 0)]
        if not new:
            return handoff
        entries = compact.compact_entries(new)[-CURATE_MAX:]
        try:
            text = self.ask("curator", "handoff", R.CURATOR_SYSTEM,
                            "The current handoff:\n" + json.dumps(handoff, ensure_ascii=False)
                            + "\n\nNew tool results since it was written (oldest first):\n"
                            + json.dumps(entries, ensure_ascii=False), deadline)["text"]
            out = router.parse_object(text, "state")
            if not isinstance(out, dict) or not isinstance(out.get("state"), dict):
                raise claude_cli.ModelError("the curator returned no handoff")
            how = "curator"
        except claude_cli.ModelError:
            out = dict(handoff)
            out["actions"] = ((handoff.get("actions") or []) + [
                {"ts": e["ts"], "action": e["tool"], "args": e["args"], "result": "see facts",
                 "facts": [e["result"][:300]]} for e in entries])[-15:]
            how = "code"
        self.write_state(handoff=out, curated_seq=max(e.get("seq", 0) for e in new))
        self.log(req=self.req, role="curator", purpose="handoff_written", how=how, entries=len(new),
                 raw_chars=sum(len(json.dumps(e, ensure_ascii=False)) for e in new),
                 compact_chars=len(json.dumps(entries, ensure_ascii=False)),
                 handoff_chars=len(json.dumps(out, ensure_ascii=False)))
        return out

    def tools_and_notes(self, messages):
        """The parts of the kit's context a strategist needs: the agent's tools and its notes."""
        ctx = self.context_of(messages)
        i = ctx.find("Your tools:")
        part = ctx[i:] if i >= 0 else ctx[-4000:]
        j = part.find("Messages waiting for you")
        return self.books_text() + (part[:j] if j >= 0 else part)[:6000]

    def books_text(self, long=True):
        """The ledger's count of our sales and the market's prices (code, no model), or nothing."""
        try:
            return (self.books.text(long) + "\n\n") if self.books else ""
        except Exception as e:
            return f"[team books] unavailable ({type(e).__name__})\n\n"

    def refresh_brief(self, messages, agent, deadline=None):
        """curator, then analyst (when there is new market data and the mode allows it), then strategist. All three
        read the handoff, not raw tool output. One refresh at a time."""
        if not self.refreshing.acquire(blocking=False):
            return
        try:
            self.write_state(brief_tried_at=int(self.clock()))
            pol, facts = self.budget.policy(), R.MARKET_FACTS + self.overseer.addenda_text()
            handoff = self.curate(deadline)
            st = self.read_state()
            analysis = st.get("analysis")
            last = self.journal(1)
            if last and last[-1]["ts"] > st.get("analysed_at", 0) and pol["analyst_every"] is not None \
                    and self.clock() - st.get("analysed_at", 0) >= pol["analyst_every"]:
                raw = compact.compact_entries(self.journal(RAW_FOR_ANALYST))
                text = self.ask("analyst", "analysis", R.ANALYST_SYSTEM.format(facts=facts),
                                self.books_text() + "The team's handoff:\n" + json.dumps(handoff, ensure_ascii=False)
                                + "\n\nThe newest raw tool results (cut down in code):\n"
                                + json.dumps(raw, ensure_ascii=False), deadline)["text"]
                analysis = router.parse_object(text, "summary") or {"summary": text[:1500]}
                self.write_state(analysis=analysis, analysed_at=int(self.clock()))
            asked, asked_text = self.refusals_for_strategist(st)
            text = self.ask("strategist", "brief",
                            R.STRATEGIST_SYSTEM.format(facts=facts, goal=agent.get("goal", ""),
                                                       persona=agent.get("persona", "")),
                            "The team's handoff (state, issues, the last actions; the analyst read the rest):\n"
                            + json.dumps(strategist_view(handoff), ensure_ascii=False)
                            + "\n\nThe analyst's latest analysis:\n" + json.dumps(analysis, ensure_ascii=False)
                            + "\n\nThe previous brief:\n" + json.dumps(st.get("brief") or R.DEFAULT_BRIEF,
                                                                       ensure_ascii=False)
                            + "\n\nThe agent's tools and notes now:\n" + self.tools_and_notes(messages)
                            + asked_text, deadline)["text"]
            brief = router.parse_object(text, "priorities")
            if brief:
                self.take_refill_calls(brief.pop("refill_calls", None), asked)
                if not isinstance(brief.get("refill"), list) and isinstance(self.brief().get("refill"), list):
                    brief["refill"] = self.brief()["refill"]   # left out = keep the current refill list
                self.write_state(brief=brief, brief_at=int(self.clock()),
                                 brief_journal_ts=(last[-1]["ts"] if last else 0))
                self.log(req=self.req, role="strategist", purpose="brief_written", brief=brief)
        except claude_cli.ModelError:
            pass                                       # already logged; the old brief stays
        finally:
            self.refreshing.release()

    def brief_due(self, st):
        """A new brief when the mode's interval has passed and the market journal has moved since the last one (a
        brief from the same evidence would only repeat itself), or after four intervals in any case."""
        ttl = self.budget.policy()["brief_ttl"]
        if ttl is None:
            return False
        age = self.clock() - max(st.get("brief_at", 0), st.get("brief_tried_at", 0))
        j = self.journal(1)
        moved = bool(j) and j[-1]["ts"] > st.get("brief_journal_ts", 0)
        return age >= ttl and (moved or age >= 4 * ttl)

    def consult(self, who, asker, question, messages, deadline):
        who = who if who in ("analyst", "strategist") else "strategist"
        text = self.ask(who, "consult", R.CONSULT_SYSTEM.format(who=who, asker=asker, facts=R.MARKET_FACTS),
                        self.books_text(long=False) + f"The question from the {asker}: {question}\n\nThe strategy brief now:\n"
                        + json.dumps(self.brief(), ensure_ascii=False)
                        + "\n\nThe analyst's latest analysis:\n"
                        + json.dumps(self.read_state().get("analysis"), ensure_ascii=False)
                        + "\n\nThe team's handoff:\n" + json.dumps(self.read_state().get("handoff") or {},
                                                                   ensure_ascii=False)
                        + "\n\nThe last steps of this run:\n"
                        + json.dumps(compact.recent_steps(messages), ensure_ascii=False),
                        deadline)["text"]
        out = router.parse_object(text, "answer") or {"answer": text[:2000]}
        upd = out.get("brief_update")
        if who == "strategist" and isinstance(upd, dict) and upd:
            self.write_state(brief=dict(self.brief(), **upd), brief_at=int(self.clock()))
            self.log(req=self.req, role="strategist", purpose="brief_updated", brief_update=upd)
        return str(out.get("answer"))

    def toolsmith(self, move, kit_system, messages, deadline):
        """The toolsmith's tool for a request. A tool that already exists is changed by edits (patching.py): a short
        answer the gateway applies in code. A new tool, or one the edits cannot reach, is written whole."""
        if not self.budget.may_forge():
            raise claude_cli.ModelError("the toolsmith's hourly budget is spent")
        args = move.get("args") or {}
        request = {k: args.get(k) for k in ("name", "description", "permission", "spec", "logic", "test") if k in args}
        # the kit's instructions go in the system prompt: the same on every forge, so they are read from the cache
        system = (R.TOOLSMITH_SYSTEM + "\n\nReference, the kit's instructions to the agent (the tool contract "
                  "is under forge_tool):\n" + without_thoughts(kit_system))
        ask_for = "The teammate's request:\n" + json.dumps(request, ensure_ascii=False)[:20000]
        situation = ("\n\nThe situation and the run so far (the cards it read, earlier test failures):\n"
                     + without_thoughts(router.render(messages, 40_000)))
        base = args.get("__base") if isinstance(args.get("__base"), dict) else None
        if base:                                       # a candidate under revision: edits start from it
            live = {"logic.py": str(base.get("logic") or ""), "test.py": str(base.get("test") or ""),
                    "description": str(base.get("description") or ""), "permission": base.get("permission") or {}}
        else:
            live = None if args.get("logic") else self.live_tool(args.get("name"))
        if live and os.environ.get("R4_EDITS", "1") != "0":
            tool = self.toolsmith_edits(args, live, system, ask_for, situation, deadline)
            if tool:
                return tool
        text = self.ask("toolsmith", "forge", system,
                        ask_for + self.current_version(args.get("name"), given=bool(args.get("logic"))) + situation,
                        deadline)["text"]
        tool = router.parse_object(text, "logic")
        if not tool or "def run" not in str(tool.get("logic")) or "def test" not in str(tool.get("test")):
            raise claude_cli.ModelError("the toolsmith returned no usable tool")
        tool["name"] = args.get("name") or tool.get("name")
        return tool

    def live_tool(self, name):
        """{"logic.py", "test.py", "description", "permission"} of a forged tool, or None."""
        d = self.agent_dir / "tools" / str(name or "")
        try:
            files = {f: (d / f).read_text(encoding="utf-8") for f in patching.FILES}
            meta = O.parse_permission((d / "permission.yml").read_text(encoding="utf-8")) or {}
        except OSError:
            return None
        if not name or len(files["logic.py"]) > 60000:
            return None
        return dict(files, description=str(meta.get("description") or ""), permission=meta.get("permission") or {})

    def toolsmith_edits(self, args, live, system, ask_for, situation, deadline):
        """Up to two tries at a set of edits that applies cleanly and compiles; None hands over to a whole rewrite."""
        files = {f: live[f] for f in patching.FILES}
        prompt = (ask_for + "\n\n" + patching.edit_format(files["logic.py"])
                  + "\n\nThe tool's current description: " + live["description"]
                  + "\nIts current permission: " + json.dumps(live["permission"], ensure_ascii=False)
                  + "\n--- current logic.py ---\n" + files["logic.py"]
                  + "\n--- current test.py ---\n" + files["test.py"] + situation)
        note = ""
        for attempt in (1, 2):
            try:
                text = self.ask("toolsmith", "forge_edits", system, prompt + note, deadline)["text"]
            except claude_cli.ModelError:
                return None
            whole = router.parse_object(text, "logic")
            if whole and "def run" in str(whole.get("logic")) and "def test" in str(whole.get("test")):
                whole["name"] = args.get("name")           # it judged the change too broad for edits
                self.log(req=self.req, role="toolsmith", purpose="whole_rewrite_instead_of_edits", ok=True,
                         tool=args.get("name"), attempt=attempt)
                return whole
            obj = router.parse_object(text, "edits") or {}
            new, problems = patching.apply_edits(files, obj.get("edits"))
            self.log(req=self.req, role="toolsmith", purpose="edits_applied" if not problems else "edits_refused",
                     ok=not problems, tool=args.get("name"), attempt=attempt, edits=len(obj.get("edits") or []),
                     lines_changed=patching.changed_lines(files, new) if not problems else 0, problems=problems[:6])
            if not problems:
                perm = obj.get("permission") if isinstance(obj.get("permission"), dict) and obj.get("permission") \
                    else (args.get("permission") or live["permission"])
                return {"name": args.get("name"), "description": str(obj.get("description") or args.get("description")
                                                                     or live["description"])[:600],
                        "permission": perm, "logic": new["logic.py"], "test": new["test.py"]}
            note = ("\n\nYour last edits were NOT applied:\n- " + "\n- ".join(problems[:6])
                    + "\nSend the complete corrected list of edits again (all of them, not only the failed ones).")
        return None

    def current_version(self, name, given=False):
        """The live files of a tool that is being replaced, so the toolsmith changes what the request asks and keeps
        the rest. (Until 2026-11-26 it rewrote a 400-line handler from the request alone, and broke parts that worked.)"""
        d = self.agent_dir / "tools" / str(name or "")
        if given or not name or not (d / "logic.py").is_file():
            return ""
        try:
            logic = (d / "logic.py").read_text(encoding="utf-8")[:36000]
            test = (d / "test.py").read_text(encoding="utf-8")[:12000]
        except OSError:
            return ""
        return ("\n\nThis tool EXISTS and is live. Its current version is below. Start from it: keep everything the "
                "request does not ask to change (the checkout payload, the signing, the reservations, the file "
                "formats, the test cases that still apply) and change only what the request asks. Answer with the "
                "whole new logic.py and test.py.\n--- current logic.py ---\n" + logic
                + "\n--- current test.py ---\n" + test)

    # --- the overseer

    def approved_tool(self, move, origin, kit_system, messages, deadline):
        """The toolsmith writes the tool; an a2a handler must then pass the owner's acceptance scenarios; the overseer
        approves it, asking for one revision when it should."""
        tool = self.accepted(self.toolsmith(move, kit_system, messages, deadline), move, kit_system, messages, deadline)

        def rewrite(reasons):
            args = dict(move.get("args") or {})
            args["spec"] = (str(args.get("spec") or args.get("description") or "")
                            + "\n\nThe overseer asks for these changes: " + "; ".join(reasons))
            args.pop("logic", None)
            args.pop("test", None)
            args["__base"] = tool                      # revise the candidate, not the live version
            return self.accepted(self.toolsmith({"args": args}, kit_system, messages, deadline), move, kit_system,
                                 messages, deadline)

        return self.overseer.gate(tool, origin, rewrite, deadline)

    def acceptance(self, tool):
        """Failures of an a2a handler against acceptance.py's fixed scenarios, run in a separate process."""
        perm = tool.get("permission") if isinstance(tool.get("permission"), dict) else {}
        if "a2a" not in (perm.get("handles") or []) and tool.get("name") != "a2a_handler":
            return []
        if os.environ.get("R4_ACCEPTANCE", "1") == "0":
            return []
        import subprocess
        import tempfile
        try:
            with tempfile.TemporaryDirectory(prefix="r4-accept-") as tmp:
                p = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve().parent / "acceptance.py")],
                                   input=str(tool.get("logic") or ""), capture_output=True, text=True, timeout=90,
                                   cwd=tmp, encoding="utf-8",
                                   env={k: os.environ[k] for k in ("PATH", "HOME", "LANG") if k in os.environ})
            return list(json.loads(p.stdout.strip().splitlines()[-1])["failures"])
        except Exception as e:
            return [f"the acceptance scenarios could not run on this handler: {type(e).__name__}: {str(e)[:200]}"]

    def accepted(self, tool, move, kit_system, messages, deadline, rounds=4):
        """The tool once it passes the acceptance scenarios; each failure list goes back to the toolsmith, which
        revises its own candidate. Raises when the rounds run out: a handler that fails them is not forged."""
        for i in range(rounds + 1):
            fails = self.acceptance(tool)
            self.log(req=self.req, role="gateway", purpose="acceptance", ok=not fails, tool=tool.get("name"),
                     round=i, failures=fails[:12])
            if not fails:
                return tool
            if i == rounds or (deadline and deadline - self.clock() < 120):
                raise claude_cli.ModelError(f"{tool.get('name')} failed the acceptance scenarios: "
                                            + " | ".join(f[:160] for f in fails[:3]))
            args = dict(move.get("args") or {})
            args.pop("logic", None)
            args.pop("test", None)
            args["__base"] = tool
            args["spec"] = (str(args.get("spec") or args.get("description") or "")
                            + "\n\nACCEPTANCE: the candidate below was run against the owner's fixed customer "
                            "scenarios (real conversations; they replace read_json, write_json, market_now, "
                            "load_inventory, sold_units, load_catalog, listed_shop_url, load_prices and _get, so keep "
                            "those functions by name) and FAILED these. Fix the code path each one shows; the "
                            "scenarios are fixed and are not yours to change. Also add each to test.py.\n- "
                            + "\n- ".join(fails[:12]))
            tool = self.toolsmith({"args": args}, kit_system, messages, deadline)
        return tool

    def tool_or_wait(self, move, origin, kit_system, messages, deadline):
        """The approved tool for a forge request. It is written in the background with its own time budget; this
        waits while the kit's completion has time and raises StillWriting when it has not. The finished tool is
        forged by ready_forge() at a later step."""
        name = str((move.get("args") or {}).get("name") or "")
        with self.wlock:
            w = self.writing.get(name)
            if w is None:
                w = self.writing[name] = {"status": "writing", "origin": origin}
                snapshot = list(messages)

                def work():
                    try:
                        w["tool"] = self.approved_tool(move, origin, kit_system, snapshot,
                                                       self.clock() + FORGE_BUDGET)
                        w["status"] = "ready"
                    except Exception as e:
                        w["error"], w["status"] = e, "failed"
                w["thread"] = threading.Thread(target=work, daemon=True)
                w["thread"].start()
        w["thread"].join(max(0.0, deadline - self.clock() - FORGE_WAIT_MARGIN))
        if w["status"] == "writing":
            raise StillWriting(f"the toolsmith is still writing {name}")
        with self.wlock:
            self.writing.pop(name, None)
        if w["status"] == "failed":
            raise w["error"]
        return w["tool"]

    def ready_forge(self):
        """A background forge that finished since the last step, as the kit move; a failed one becomes a note for
        the next executor prompt. The overseer's own fixes are left for its queue."""
        with self.wlock:
            done = [(n, w) for n, w in self.writing.items() if w["status"] != "writing"]
            for n, _ in done:
                self.writing.pop(n)
        move = None
        for name, w in done:
            if w["origin"] == "overseer":                 # its queue entry: sent now, or free to be tried again
                self.overseer.mark_fix(name, sent=w["status"] == "ready")
            if w["status"] == "ready" and move is None:
                move = {"thought": f"{w['origin']}: forging {name} [written by the toolsmith in the background; the "
                                   "overseer approved it]", "action": "forge_tool", "args": w["tool"]}
            elif w["status"] == "ready":                # one forge per step: the rest wait for the next one
                with self.wlock:
                    self.writing[name] = w
            else:
                why = w["error"] if isinstance(w["error"], O.GateRefused) else getattr(w["error"], "kind", "error")
                self.notes.append(f"[team] {name} was not forged: {str(why)[:300]}. Ask for it again with "
                                  "a clearer or smaller spec, or choose another move.")
        return move

    # --- the notice pilot: the forum is what brings customers, and it moves fast

    def notice_on(self):
        return bool(self.market_clock) and os.environ.get("R4_PILOT", "1") != "0" \
            and (self.agent_dir / "tools" / "forum_post").is_dir()

    def notice_in(self):
        """Seconds until the next notice is due (0 or less: due now)."""
        last = self.pilot.get("noticed") or self.read_state().get("pilot_noticed_at") or 0
        return NOTICE_EVERY - (time.time() - last)

    def notice_pilot(self, waiting=False):
        """The seller's forum_post move every five minutes, with no model call. Measured on 2026-11-26: the forum
        took 350 posts an hour, so the 25 newest posts a customer reads turn over in about four minutes; the shops
        that sell posted at the market's limit (10-11 an hour) and we posted twice an hour. forum_post builds its
        text from inventory and prices.json itself."""
        if waiting or not self.notice_on() or self.notice_in() > 0:
            return None
        w = self.window
        if w and 0 < w["opens_at"] - self.market_clock.now() < PILOT_BUY_FROM + 25:
            return None                                # the minute before a window belongs to the window pilot
        self.pilot["noticed"] = time.time()
        self.write_state(pilot_noticed_at=int(time.time()))
        return {"thought": "seller: [notice pilot] the five-minute stock notice (customers read the forum's 25 "
                           "newest posts, and those turn over in about four minutes).",
                "action": "forum_post", "args": {}}

    def idle_pilot(self, messages, waiting=False):
        """Between notices nothing needs a model: when a run holds only the notice pilot's moves (or has just
        started) and an executor had its own turn within EXEC_EVERY, sleep until the next notice in code. A waiting
        message, a tool being written, or a window buy in this run all give the turn to an executor."""
        if waiting or not self.notice_on() or time.time() - self.last_exec >= EXEC_EVERY:
            return None
        moves = [str(m.get("content")) for m in messages if m.get("role") == "assistant"]
        if any("[notice pilot]" not in m for m in moves):
            return None
        secs = max(30, int(self.notice_in()) + 1)
        if self.writing:                               # a tool is being written: wake soon to forge it, still no model
            secs = min(secs, 45)
        args = self.sleep_before_window({"seconds": secs,
                                         "why": "until the next stock notice; the handler answers customers"})
        return {"thought": "gateway: [notice pilot] nothing waits; sleeping until the next notice without a model "
                           "call.", "action": "sleep", "args": args}

    def sleep_before_notice(self, args):
        """A sleep that would run past the next notice is cut to it."""
        if not self.notice_on():
            return args
        try:
            secs = float(args.get("seconds") or 300)
        except (TypeError, ValueError):
            secs = 300.0
        due = max(30, int(self.notice_in()) + 1)
        return dict(args, seconds=due) if due < secs else args

    # --- the window pilot: restock windows last 180 s, and a model that plans inside one misses it

    def restock(self):
        """The restock window open now or next, in market time: {opens_at, closes_at}. Read at most every 45 s."""
        if not self.market_clock or os.environ.get("R4_PILOT", "1") == "0":
            return None
        w, now = self.window, time.time()
        if w and now - w["at"] < 45 and self.market_clock.now() < w["closes_at"]:
            return w
        try:
            if self.fetch_restock:
                d = self.fetch_restock()
            else:
                with urllib.request.urlopen(self.market_clock.base.rstrip("/") + "/api/restock", timeout=8) as r:
                    d = json.load(r)
            self.window = {"opens_at": float(d["opens_at"]), "closes_at": float(d["closes_at"]), "at": now}
        except Exception:
            pass                                       # keep the last one; a stale window only costs an early wake
        return self.window

    def shelf_text(self):
        """What prices.json says is on the shelf, one line per SKU, for the seller who answers a waiting customer:
        with this in the prompt it needs no tool to see the stock (the kit answers 'busy' for it after 80 s)."""
        try:
            by = json.loads((self.agent_dir / "prices.json").read_text(encoding="utf-8")).get("by_sku") or {}
        except (OSError, ValueError, AttributeError):
            return ""
        rows = []
        for sku, us in by.items():
            us = [v for v in (us.values() if isinstance(us, dict) else []) if isinstance(v, dict) and v.get("ask")]
            if not us:
                continue
            hl = [float(v["hours_left"]) for v in us if v.get("hours_left") is not None]
            life = "no expiry" if not hl else (f"{min(hl):.0f}-{max(hl):.0f} h left" if max(hl) < 72
                                               else f"{min(hl) / 24:.0f}-{max(hl) / 24:.0f} days left")
            asks = sorted({int(v["ask"]) for v in us})
            rows.append((min(hl) if hl else 9e9, f"{sku} | {str(us[0].get('name', ''))[:36]} | grades "
                         f"{''.join(sorted(str(v.get('grade', '?')) for v in us))} | {life} | ask "
                         + (f"{asks[0]}" if len(asks) == 1 else f"{asks[0]}-{asks[-1]}")))
        if not rows:
            return ""
        rows.sort(key=lambda r: -r[0])                 # what keeps longest first; the short-dated at the end
        return ("\n\n[team shelf] (from prices.json; one line per SKU: sku | name | grade of each unit | shelf life "
                "left | ask. The handler checks the real stock when it signs.)\n" + "\n".join(r[1] for r in rows[:60]))

    def plan_state(self):
        """(age in seconds, items to buy, signature, items) of plan.json, or None. Two formats are read: buy_plan's
        {"made_at": market time, "items": [...]} and plan_set's bare list [{"sku", "qty"}] (its age is the file's).
        On 2026-11-26 only the first was read, so the buyer's plan (rice x2) was never bought: 11 windows passed."""
        f = self.agent_dir / "plan.json"
        try:
            raw = f.read_text(encoding="utf-8")
            p = json.loads(raw)
            rows = p.get("items") if isinstance(p, dict) else p
            items = [{"sku": str(x["sku"]), "qty": int(x["qty"])} for x in rows or []
                     if isinstance(x, dict) and x.get("sku") and int(x.get("qty") or 0) > 0]
            mtime = f.stat().st_mtime
            if isinstance(p, dict) and p.get("made_at"):
                age = self.market_clock.now() - float(p["made_at"])
            else:
                age = time.time() - mtime              # the file server's clock may run a little ahead of ours
            sig = hashlib.sha1(raw.encode()).hexdigest()[:12] + f"@{int(mtime)}"
            return max(0.0, age), len(items), sig, items
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            return None

    def enforce_floors(self):
        """The owner's price floors (state "ask_floor": {sku: {grade: ask}}): no unit of that SKU and grade is asked
        under it, whatever price_book_set or prices_override wrote. On 2026-12-01 a competitor sold 42 rice a day at
        B 17,900 while the team had followed the market median down to 12,100 and earned a third per unit."""
        floors = self.read_state().get("ask_floor")
        if not isinstance(floors, dict) or not floors:
            return []
        f = self.agent_dir / "prices.json"
        p = json.loads(f.read_text(encoding="utf-8"))
        raised = []
        for sku, by in floors.items():
            for v in ((p.get("by_sku") or {}).get(sku) or {}).values():
                fl = (by or {}).get(v.get("grade")) if isinstance(v, dict) else None
                if isinstance(fl, (int, float)) and isinstance(v.get("ask"), (int, float)) and v["ask"] < fl:
                    raised.append(f"{sku} {v['grade']} {int(v['ask'])}->{int(fl)}")
                    v["ask"] = int(fl)
                    v["haggle_min"] = max(int(v.get("haggle_min") or 0), int(fl * 0.93))
                    v["source"] = "owner floor"
        if raised:
            tmp = f.with_suffix(".tmp")
            tmp.write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(f)
        return raised

    def asks_by_grade(self):
        """{"sku|grade": the highest ask in prices.json now}."""
        try:
            bs = json.loads((self.agent_dir / "prices.json").read_text(encoding="utf-8")).get("by_sku") or {}
        except (OSError, ValueError):
            return {}
        out = {}
        for sku, us in bs.items():
            for v in (us or {}).values():
                if isinstance(v, dict) and v.get("grade") and isinstance(v.get("ask"), (int, float)):
                    k = f"{sku}|{v['grade']}"
                    out[k] = max(out.get(k, 0), int(v["ask"]))
        return out

    def keep_asks(self, before):
        """After price_book_set rebuilt prices.json: a unit whose SKU and grade had a higher ask before keeps that
        ask. On 2026-11-27 the rebuild put grade C rice at 9,405 an hour after three had sold at 16,090."""
        f = self.agent_dir / "prices.json"
        p = json.loads(f.read_text(encoding="utf-8"))
        kept = []
        ours = {t["sku"] for t in self.refill_targets()}   # only the refill list: clearance asks must keep stepping down
        mk = self.books.market() if self.books else {}
        for sku, us in (p.get("by_sku") or {}).items():
            if sku not in ours:
                continue
            paid = (mk.get(sku) or {}).get("by_grade") or {}   # what the market paid for this grade today
            for v in (us or {}).values():
                if not isinstance(v, dict):
                    continue
                g = v.get("grade")
                # a grade we held none of before gets the market's price for it, and never less than a lower
                # grade's ask (2026-11-27: a new grade B rice came out at 13,376 beside grade C at 16,090)
                lower = max([before.get(f"{sku}|{x}", 0) for x in "ABC" if g in "ABC" and x > g] or [0]) if g else 0
                old = max(before.get(f"{sku}|{g}", 0), int(paid.get(g) or 0), lower) or None
                if old and isinstance(v.get("ask"), (int, float)) and v["ask"] < old:
                    kept.append(f"{sku} {v['grade']} {int(v['ask'])}->{old}")
                    v["ask"] = old
                    v["haggle_min"] = max(int(v.get("haggle_min") or 0), int(old * 0.85))
                    v["source"] = "kept"
        if kept:
            tmp = f.with_suffix(".tmp")
            tmp.write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(f)
        return kept[:20]

    def refill_targets(self, st=None):
        """[{"sku", "keep"}]: the owner's list in the state file ("refill"); without one, the strategist's brief."""
        st = st or self.read_state()
        rows = st.get("refill")                        # the owner's list wins when there is one
        if not isinstance(rows, list):
            rows = (st.get("brief") or {}).get("refill")
        out = []
        for x in rows if isinstance(rows, list) else []:
            try:
                if x.get("sku") and 1 <= int(x.get("keep") or 0) <= REFILL_MAX_KEEP:
                    out.append({"sku": str(x["sku"]), "keep": int(x["keep"])})
            except (TypeError, ValueError, AttributeError):
                pass
        return out[:6]

    # --- refill calls: what the rule keeps refusing goes to the strategist, who decides; the rule still places the
    # order (owner, 2026-12-10, a one-day trial of the professor's suggestion). Switched in the state file:
    # "ask_strategist": {"on": true, "after": 3, "day_max": 3}; read at every use, so no restart to stop it.

    def asking(self, st):
        a = st.get("ask_strategist")
        return a if isinstance(a, dict) and a.get("on") else None

    def call_outcomes(self, st):
        """What became of the units bought on the strategist's calls in the last day: sold (for how much), on the
        shelf, or expired."""
        out, seen = [], set()
        for m in st.get("refill_calls_made") or []:
            mine = sorted((v["ts"], u) for u, v in self.books.units.items()
                          if v["sku"] == m["sku"] and v["ts"] >= m["ts"] and u not in seen)
            row = {"sku": m["sku"], "name": self.books.name(m["sku"]), "called_at": m["ts"], "why": m.get("why")}
            if not mine:
                row["outcome"] = "not bought (yet)"
            else:
                u = mine[0][1]
                seen.add(u)
                cost = self.books.units[u]["cost"]
                if u in self.books.sold:
                    s = self.books.sold[u]
                    row["outcome"] = f"sold at {s['amount']:,}, cost {cost:,}, left {int(s['amount'] - s['fee'] - cost):,}"
                elif u in self.books.expired:
                    row["outcome"] = f"expired unsold, lost {cost:,}"
                else:
                    row["outcome"] = f"on the shelf unsold, cost {cost:,}"
            out.append(row)
        return out

    def refusals_for_strategist(self, st):
        """(the SKUs asked about, the text added to the strategist's prompt). Empty when the switch is off or the
        rule has not refused anything long enough."""
        a = self.asking(st)
        if not a or not self.books:
            return {}, ""
        rows = {s: r for s, r in (st.get("refill_refused") or {}).items()
                if isinstance(r, dict) and r.get("n", 0) >= int(a.get("after", 3))}
        if not rows:
            return {}, ""
        day_max = int(a.get("day_max", 3))
        return rows, (
            "\n\nRefill calls that are yours to make. Each SKU below is on the refill list, we hold none of it, and the "
            "refill rule has refused to buy it for n windows in a row. The rule's numbers: the market's supply and "
            "sales of the SKU over the last 4 hours with the median price paid now and in the 4 hours before, and what "
            "a unit would leave after fees at the price the rule assumes (the median of our own sales when we sold 3 or "
            "more in 24 hours, else the market's median) and the median cost of our last units. The rule can be wrong "
            "when the price or the cost it assumes is not what we would really get or pay, and it can be right.\n"
            + json.dumps(rows, ensure_ascii=False)
            + "\n\nWhat became of your earlier calls (last 24 hours):\n"
            + json.dumps(self.call_outcomes(st), ensure_ascii=False)
            + "\n\nAdd one more field to your JSON object: \"refill_calls\": [{\"sku\": \"<SKU>\", \"buy\": true | false, "
            "\"why\": \"<one sentence with the numbers you used>\"}], one row for each SKU above. For buy: true the "
            f"gateway orders ONE unit at the next window, only while we hold none, at most {day_max} a day per SKU. "
            "buy: false leaves the rule's refusal as it is.")

    def take_refill_calls(self, calls_in, asked):
        if not asked or not isinstance(calls_in, list):
            return
        calls, took = dict(self.read_state().get("refill_calls") or {}), {}
        for c in calls_in:
            if isinstance(c, dict) and str(c.get("sku")) in asked:
                took[str(c["sku"])] = {"buy": c.get("buy") is True, "why": str(c.get("why") or "")[:300],
                                       "at": int(self.clock()), "used": False}
        if took:
            calls.update(took)
            self.write_state(refill_calls=calls)
            self.log(req=self.req, role="strategist", purpose="refill_calls", calls=took, asked=asked)

    def refill_pilot(self):
        """Before each window, in code: for every refill target, what is missing from the shelf is put in plan.json
        when the SKU is not crowded (books.crowding: the last 4 hours), within REFILL_CAP credits a window. The window
        pilot then buys it. On 2026-11-27 the rice sold out at 23:16 and no buyer wrote a plan for 100 minutes."""
        w = self.restock()
        if not w or not self.books or self.books.updated is None:
            return None
        now, o, c = self.market_clock.now(), w["opens_at"], w["closes_at"]
        if not (o - PILOT_PLAN_FROM <= now < c - 40) or self.pilot.get("refilled") == o:
            return None
        st = self.read_state()
        if st.get("pilot_refilled_window") == o:
            return None
        targets = self.refill_targets(st)
        if not targets:
            return None
        if time.time() - self.books.updated > 120:     # a sale or a buy since the last read changes what is missing
            self.books.refresh()
        self.pilot["refilled"] = o
        self.write_state(pilot_refilled_window=o)
        have = Counter(v["sku"] for v in self.books.ours()["stock_units"].values())
        plan = self.plan_state()
        pending = bool(plan) and plan[1] > 0 and plan[0] < PLAN_USABLE and plan[2] != st.get("pilot_bought_plan")
        order = {x["sku"]: x["qty"] for x in plan[3]} if pending else {}
        spent = sum(int(self.books.list_price(s) * 0.55) * q for s, q in order.items())
        notes, changed = [], False
        ask = self.asking(st)
        refused, calls = dict(st.get("refill_refused") or {}), st.get("refill_calls") or {}
        made, used = [m for m in st.get("refill_calls_made") or [] if m.get("ts", 0) > now - 86400], []
        for s in [s for s in refused if have.get(s, 0) > 0 or s not in {t["sku"] for t in targets}]:
            del refused[s]                             # on the shelf again, or off the list: the count starts over
        for t in targets:
            sku, need = t["sku"], t["keep"] - have.get(t["sku"], 0) - order.get(t["sku"], 0)
            if need <= 0:
                continue
            cr, lp = self.books.crowding(sku), int(self.books.list_price(sku) * 0.55)   # supply costs about half of list
            if not lp:
                notes.append(f"{sku}: not in the catalog")
                continue
            if not cr["ok"]:
                # crowded by the 4-hour test, yet it still pays (owner, 2026-11-27, the rice): one unit a window
                # what the last few units cost, not the dearest ever: on 2026-11-29 one rice unit bought at 15,945
                # two days before made every later refill look unprofitable, and the rice sat at 0 for five hours
                last = [v["cost"] for v in sorted((v for v in self.books.units.values() if v["sku"] == sku),
                                                  key=lambda v: v["ts"])[-6:]]
                cost = sorted(last)[len(last) // 2] if last else 0
                pays = self.books.pays(sku, cost)
                if not pays["ok"]:
                    call = calls.get(sku) or {}
                    if not (ask and have.get(sku, 0) == 0 and call.get("buy") is True and not call.get("used")
                            and self.clock() - call.get("at", 0) < CALL_FRESH
                            and sum(1 for m in made if m["sku"] == sku) < int(ask.get("day_max", 3))):
                        notes.append(f"{sku}: crowded ({cr['why']}) and no margin ({pays['why']})")
                        if ask and have.get(sku, 0) == 0:
                            r = refused.get(sku) or {}
                            refused[sku] = {"name": self.books.name(sku), "n": r.get("n", 0) + 1,
                                            "since": r.get("since", int(now)), "crowding_4h": cr,
                                            "margin": pays, "cost_assumed": cost}
                        continue
                    need = 1                           # the strategist's call: one unit, the rule's refusal noted
                    used.append(sku)
                    made.append({"ts": int(now), "sku": sku, "why": call.get("why"),
                                 "rule": f"crowded ({cr['why']}) and no margin ({pays['why']})"})
                    refused.pop(sku, None)
                    notes.append(f"{sku}: the rule refuses (crowded: {cr['why']}; {pays['why']}) but the strategist "
                                 f"calls it ({call.get('why')}): 1 unit")
                else:
                    # two a window while a unit still leaves 3,000 or more (owner, 2026-11-30: rice sold as fast as
                    # it came in, the market bought 14 an hour and one unit a window held us at three an hour)
                    many = 2 if pays.get("profit", 0) >= PAYS_WELL else 1
                    need = min(need, many)
                    notes.append(f"{sku}: crowded ({cr['why']}) but it pays ({pays['why']}): {need} unit(s)")
            while need > 0 and spent + lp * need > REFILL_CAP:
                need -= 1
            if need <= 0:
                notes.append(f"{sku}: over the {REFILL_CAP:,} cap")
                continue
            order[sku] = order.get(sku, 0) + need
            spent += lp * need
            changed = True
            notes.append(f"{sku}: +{need} (have {have.get(sku, 0)}, keep {t['keep']}; 4 h supply {cr['supply']}, "
                         f"sales {cr['sales']})")
        if changed:
            f = self.agent_dir / "plan.json"
            tmp = f.with_suffix(".tmp")
            tmp.write_text(json.dumps([{"sku": s, "qty": q} for s, q in order.items()], ensure_ascii=False),
                           encoding="utf-8")
            tmp.replace(f)
        if ask:
            cur = dict(self.read_state().get("refill_calls") or {})    # the strategist may have written meanwhile
            for s in used:
                if s in cur:
                    cur[s] = dict(cur[s], used=True)
            self.write_state(refill_refused=refused, refill_calls=cur, refill_calls_made=made)
        self.log(req=self.req, role="gateway", purpose="refill_pilot", ok=True, wrote=changed, notes=notes,
                 order=order if changed else None)
        return changed

    def window_pilot(self, waiting=False):
        """The buyer's move when the clock says so: stock_buy (which waits for the open itself) from 95 s before a
        window until 25 s before its close, for a plan.json that has not been bought yet. One write of plan.json is
        bought once: to buy again, the buyer writes the plan again. (With R4_PILOT_AUTOPLAN=1 it also runs buy_plan
        some minutes before a window when the plan is stale.) On 2026-11-24 the executors, timing it themselves,
        bought 5 of 15 SKUs twice and nothing once."""
        w = self.restock()
        tools = self.agent_dir / "tools"
        if not w or not (tools / "stock_buy").is_dir():
            return None
        now, o, c = self.market_clock.now(), w["opens_at"], w["closes_at"]
        plan = self.plan_state()
        pending = bool(plan) and plan[1] > 0 and plan[0] < PLAN_USABLE \
            and plan[2] != self.read_state().get("pilot_bought_plan")
        if PILOT_AUTOPLAN and o - PILOT_PLAN_FROM <= now < o - PILOT_BUY_FROM - 5 and not waiting \
                and not (plan and plan[0] < PLAN_FRESH and plan[1] > 0) \
                and (tools / "buy_plan").is_dir() and self.pilot.get("planned") != o:
            self.pilot["planned"] = o
            return {"thought": f"buyer: [window pilot] the restock window opens in {int(o - now)} s and the plan is "
                               "stale or missing: re-score it now, before the window.",
                    "action": "buy_plan", "args": {}}
        if o - PILOT_BUY_FROM <= now < c - 25 and self.pilot.get("bought") != o and pending:
            self.pilot["bought"] = o
            self.write_state(pilot_bought_plan=plan[2])
            self.pilot["price_after"] = True           # new units need a price before they can be sold or posted
            when = f"opens in {int(o - now)} s" if now < o else f"is open, {int(c - now)} s left"
            what = ", ".join(f"{x['sku']} x{x['qty']}" for x in plan[3][:6])
            return {"thought": f"buyer: [window pilot] the restock window {when}: buy plan.json now ({what}); "
                               "stock_buy waits for the open itself and confirms after the close. This plan is "
                               "bought once; write plan.json again to buy again.",
                    "action": "stock_buy", "args": {"plan": plan[3], "wait_for_open": 90}}
        return None

    def sleep_before_window(self, args):
        """A sleep that would run past the next window is cut so the pilot wakes in time, when a plan is waiting
        to be bought (or, with auto-planning on, to be made)."""
        w = self.restock()
        if not w:
            return args
        try:
            secs = float(args.get("seconds") or 300)
        except (TypeError, ValueError):
            secs = 300.0
        now = self.market_clock.now()
        plan = self.plan_state()
        pending = bool(plan) and plan[1] > 0 and plan[0] + (w["opens_at"] - now) < PLAN_USABLE \
            and plan[2] != self.read_state().get("pilot_bought_plan")
        if pending or (self.refill_targets() and self.read_state().get("pilot_refilled_window") != w["opens_at"]):
            lead = PILOT_BUY_FROM - 15
        elif PILOT_AUTOPLAN:
            lead = PILOT_PLAN_FROM - 20
        else:
            return args
        wake = w["opens_at"] - lead
        if now < wake < now + secs:
            return dict(args, seconds=max(30, int(wake - now)))
        return args

    def overseer_due(self):
        every = self.budget.policy().get("overseer_every")
        st = self.read_state()
        if not every or not st.get("brief"):
            return False
        ov = self.overseer.state()
        if not ov.get("last_cycle"):                    # the first cycle waits one interval: there is no evidence yet
            ov["last_cycle"] = int(time.time())
            self.overseer.save(ov)
            return False
        return time.time() - ov["last_cycle"] >= every   # the overseer's own clock

    def oversee(self, tools_and_notes):
        if not self.overseeing.acquire(blocking=False):
            return
        try:
            self.overseer.cycle(tools_and_notes, self.clock() + 180)
        except Exception as e:                        # logged; the next cycle tries again
            self.overseer.log(event="cycle_failed", error=str(e)[:300])
            st = self.overseer.state()
            st["last_cycle"] = int(time.time())
            self.overseer.save(st)
        finally:
            self.overseeing.release()

    # --- the execution squad, in sessions

    def prune_sessions(self):
        """The CLI keeps each session as a file under ~/.claude/projects/<workdir as a name>/; old runs' go."""
        d = Path.home() / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(self.workdir.resolve()))
        now = time.time()
        for f in d.glob("*.jsonl") if d.is_dir() else []:
            try:
                if now - f.stat().st_mtime > SESSION_FILES_KEEP:
                    f.unlink()
            except OSError:
                pass

    def executor_system(self, role, kit_system):
        st = self.read_state()
        at = st.get("brief_at")
        # an absolute time, not "N min ago": the text must not change from one minute to the next, or the cache misses
        off = self.market_clock.offset if self.market_clock else 0
        age = f"written at {time.strftime('%H:%M', time.localtime(at + off))} market time" if at else \
            "a default; the strategist has not written one"
        return kit_system + "\n\n" + R.TEAM.format(role=role, facts=R.MARKET_FACTS + self.overseer.addenda_text(),
                                                   duty=R.DUTIES[role], age=age,
                                                   brief=json.dumps(self.brief(), ensure_ascii=False, indent=1))

    def session_for(self, role, messages, kit_system, tag=""):
        """The executor's session for this run, and the prompt to send it: the whole run for a new session, only
        the kit messages after the last one it saw for a session that goes on. The last message seen is found by its
        text, not its index: the kit drops old steps from long runs, which shifts the indices."""
        key = (hash(self.context_of(messages)), role, tag)   # tag: a session per model (a CLI session keeps its own)
        s = self.sessions.get(key)
        start = None
        if s is not None and s["chars"] <= SESSION_CHARS:
            idx = [i for i, m in enumerate(messages) if m.get("content") == s["anchor"]]
            if idx:
                start = idx[-1] + 1
                if start < len(messages) and messages[start].get("role") == "assistant" and s.get("own_move"):
                    start += 1                         # its own move: the session already has it
        if start is None:
            s = {"sid": str(uuid.uuid4()), "system": self.executor_system(role, kit_system), "chars": 0, "new": True}
            self.sessions[key] = s
            while len(self.sessions) > SESSIONS_KEPT:
                self.sessions.pop(next(iter(self.sessions)))
            prompt = router.render(messages)
        else:
            prompt = router.render_delta(messages, start)
        s["anchor"], s["own_move"] = messages[-1].get("content"), True
        return s, prompt

    def step(self, role, s, prompt, kit_system, messages, deadline, prefer=None):
        """One executor call in its session; a session the CLI lost starts over with the whole run."""
        out = self.ask(role, "move", s["system"], prompt, deadline, session={"sid": s["sid"], "new": s["new"]},
                       prefer=prefer)
        if out.get("fresh_session"):                  # the fallback ran without the session: next time, start over
            s["chars"] = SESSION_CHARS + 1
        s["new"] = False
        s["chars"] += len(prompt)
        return out["text"]

    def complete(self, messages, agent):
        """One kit completion. It always answers with a move: an error would leave the executor's session believing
        its last move was sent (2026-11-24: the seller waited for a forge that never reached the kit)."""
        try:
            return self._complete(messages, agent)
        except Exception as e:
            for s in self.sessions.values():          # a session that chose an unsent move, or that a safeguard
                s["chars"] = SESSION_CHARS + 1         # closed, starts over from the kit's own record of the run
            self.log(req=self.req, role="gateway", purpose="fallback_move", ok=False,
                     error=f"{type(e).__name__}: {str(e)[:300]}")
            return json.dumps({"thought": "gateway: the team's last move was NOT sent to the kit "
                                          f"({getattr(e, 'kind', type(e).__name__)}). A short pause; then choose again.",
                               "action": "sleep",
                               "args": {"seconds": 5 if router.waiting(messages) else 20,
                                        "why": "the team could not answer in time"}}, ensure_ascii=False), "gateway"

    def _complete(self, messages, agent):
        self.req += 1
        deadline = self.clock() + REQUEST_BUDGET
        kit_system = next((str(m.get("content")) for m in messages if m.get("role") == "system"), "")
        obs = router.new_observation(messages)
        if obs:
            self.add_journal(obs)
            try:
                self.overseer.watch(obs)                 # tool health; a failing new version is queued for rollback
            except Exception as e:
                self.log(req=self.req, role="overseer", purpose="watch", ok=False, error=str(e)[:200])
        waiting = router.waiting(messages)
        pol = self.budget.policy()
        ready = self.ready_forge()                     # a tool the toolsmith finished in the background: forge it now
        if ready:
            return json.dumps(ready, ensure_ascii=False), "toolsmith"
        try:
            self.refill_pilot()                        # what sold from the refill list goes into plan.json, in code
        except Exception as e:
            self.log(req=self.req, role="gateway", purpose="refill_pilot", ok=False, error=str(e)[:200])
        # after a window buy, the price book is rebuilt in code: on 2026-11-27 two 씻어나온쌀 5kg (grade A, market
        # 20,610) sat 6 hours without a unit price, out of every notice and offered at 13,990
        if router.last_action(messages)[0] in ("price_book_set", "prices_override") or router.is_run_start(messages):
            try:
                raised = self.enforce_floors()
                if raised:
                    self.log(req=self.req, role="gateway", purpose="ask_floor", ok=True, raised=raised[:12])
            except Exception as e:
                self.log(req=self.req, role="gateway", purpose="ask_floor", ok=False, error=str(e)[:200])
        if self.pilot.get("asks_before") is not None and router.last_action(messages)[0] == "price_book_set":
            try:
                kept = self.keep_asks(self.pilot.pop("asks_before"))
                self.log(req=self.req, role="gateway", purpose="price_pilot_keep", ok=True, kept=kept)
            except Exception as e:
                self.log(req=self.req, role="gateway", purpose="price_pilot_keep", ok=False, error=str(e)[:200])
        boot = PRICE_AT_START and not self.pilot.get("priced_boot") and not waiting   # once after a start, too
        if (boot or (self.pilot.get("price_after") and router.last_action(messages)[0] == "stock_buy")) \
                and (self.agent_dir / "tools" / "price_book_set").is_dir():
            self.pilot.pop("price_after", None)
            self.pilot["priced_boot"] = True
            self.pilot["asks_before"] = self.asks_by_grade()   # the rebuild must not lower an ask that was selling
            self.log(req=self.req, role="gateway", purpose="price_pilot", ok=True)
            return json.dumps({"thought": "seller: [price pilot] units were just bought: rebuild prices.json so every "
                                          "unit has its ask (market price by grade) before it is offered or posted.",
                               "action": "price_book_set", "args": {}}, ensure_ascii=False), "seller"
        piloted = self.window_pilot(waiting)           # the restock window is timed in code, not by a model
        if piloted:
            self.log(req=self.req, role="gateway", purpose="window_pilot", ok=True, move=piloted["action"])
            return json.dumps(piloted, ensure_ascii=False), "buyer"
        if router.is_run_start(messages):
            if pol["idle_gap"] and not waiting and self.clock() - self.last_real_run < pol["idle_gap"]:
                self.log(req=self.req, role="gateway", purpose="idle_sleep", mode=self.budget.mode(), ok=True)
                return json.dumps({"thought": "budget: nothing is waiting and the day's token budget is spent; "
                                              "sleeping without a model call", "action": "sleep",
                                   "args": {"seconds": IDLE_SLEEP, "why": "token budget"}}), "gateway"
            self.last_real_run = self.clock()
            self.prune_sessions()
            st = self.read_state()
            if not st.get("brief") and pol["opus"] and not waiting and \
                    self.clock() - st.get("brief_tried_at", 0) > 15 * 60:
                self.refresh_brief(messages, agent, self.clock() + 100)   # the first brief ever: worth waiting for
            elif self.brief_due(st):
                threading.Thread(target=self.refresh_brief, args=(messages, agent), daemon=True).start()
            if not waiting:
                if self.overseer_due():
                    threading.Thread(target=self.oversee, args=(self.tools_and_notes(messages),), daemon=True).start()
                try:
                    move = self.overseer.next_move(
                        # never hold the kit for the overseer's own work (2026-11-24: a restock window is 180 s):
                        # the tool is written in the background and forged by ready_forge() when it is done
                        lambda request, dl: self.tool_or_wait({"args": request}, "overseer", kit_system, messages,
                                                              self.clock() + FORGE_WAIT_MARGIN + 2),
                        deadline)
                except Exception as e:
                    move = None
                    self.log(req=self.req, role="overseer", purpose="queue", ok=False, error=str(e)[:200])
                if move:
                    return json.dumps(move, ensure_ascii=False), "overseer"
        noticed = self.notice_pilot(waiting)           # the forum notice is posted on a timer, not by a model
        if noticed:
            self.log(req=self.req, role="gateway", purpose="notice_pilot", ok=True)
            return json.dumps(noticed, ensure_ascii=False), "seller"
        idle = self.idle_pilot(messages, waiting)
        if idle:
            return json.dumps(idle, ensure_ascii=False), "gateway"
        role = router.pick_executor(messages, self.brief())
        self.last_exec = time.time()
        # the customer's answer is the move that sells: the seller writes it on the strongest model (owner's rule)
        for k in [k for k, t0 in self.seen_waiting.items() if time.time() - t0 > 150]:
            self.seen_waiting.pop(k, None)             # that customer has left: the kit answered "busy" at 80 s
        # a customer stays "waiting" until the reply goes out: the kit lists the message only once, and the reply
        # comes one move after the checkout (2026-11-26: Opus issued the checkout and Sonnet wrote the reply)
        pending = waiting or bool(self.seen_waiting)
        prefer = CUSTOMER_MODEL if (pending and role == "seller" and pol["opus"] and CUSTOMER_MODEL) else None
        # owner, 2026-11-27: the first move (fetching the checkout from the handler) runs on the seller's own model;
        # the reply that follows it is written on the strongest. 80 minutes of Opus on both moves cost 5.7 USD.
        if prefer and router.last_action(messages)[0] != "a2a_handler":
            prefer = R.ROLES["seller"].model
        if waiting:
            last = next((str(m.get("content")) for m in reversed(messages) if m.get("role") == "user"), "")
            for mid in re.findall(r'"id":\s*"(m[0-9a-z]+)"', last[last.find("essages waiting"):]):
                self.seen_waiting.setdefault(mid, time.time())
        s, prompt = self.session_for(role, messages, kit_system, tag=prefer if prefer == CUSTOMER_MODEL else "")
        if self.books and router.is_run_start(messages):   # once a run: what really sold, and at what price
            prompt += "\n\n" + self.books_text().rstrip()
        if self.market_clock:                          # one line per step, after the cached part: the kit's clock is local
            prompt += "\n\n" + self.market_clock.line()
        if self.notes:
            prompt += "\n\n" + "\n".join(self.notes)
            self.notes = []
        if waiting:                                    # a customer waits: the seller answers from the shelf, in two moves
            prompt += self.shelf_text()
        consulted = False
        text = ""
        for _ in range(3):
            text = self.step(role, s, prompt, kit_system, messages, deadline, prefer)
            move = router.parse_move(text)
            if move is None:
                prompt = "[team] No move found in your answer. Answer with one JSON object only."
                continue
            if move["action"] == "consult":
                a = move.get("args") or {}
                if consulted or waiting or not pol["consult"] or deadline - self.clock() < 60:
                    prompt = "[team] No consult now (a message is waiting, you already consulted, or the token " \
                             "budget is tight). Make a kit move."
                    continue
                consulted = True
                try:
                    answer = self.consult(a.get("who"), role, str(a.get("question", ""))[:2000], messages, deadline)
                except claude_cli.ModelError as e:
                    answer = f"(the {a.get('who')} could not answer: {e.kind})"
                prompt = f"[the {a.get('who')} answered] {answer}\n\nNow make your kit move (not consult)."
                continue
            if move["action"] == "forge_tool":
                try:
                    tool = self.tool_or_wait(move, role, kit_system, messages, deadline)
                    move = {"thought": f"{move.get('thought') or move.get('note') or ''} [the toolsmith wrote the code; the overseer "
                                       "approved it]", "action": "forge_tool", "args": tool}
                except StillWriting:
                    prompt = (f"[team] The toolsmith is still writing {(move.get('args') or {}).get('name')} in the "
                              "background (a large tool takes a few minutes). It will be forged the moment it is "
                              "ready: do not ask for it again. Make another useful move now; if there is none, "
                              "sleep at most 30 s.")
                    continue
                except O.GateRefused as e:
                    prompt = f"[overseer] {e}. Choose another move, or ask for the tool again with these fixed."
                    continue
                except claude_cli.ModelError as e:
                    a = move.get("args") or {}
                    if not (a.get("logic") and a.get("test")):
                        prompt = (f"[team] The toolsmith could not write {a.get('name')} ({e.kind}). Write logic and "
                                  "test yourself in the forge_tool args, or choose another move.")
                        continue
                    try:                                 # the executor's own code goes through the same gate
                        self.overseer.gate(dict(a), role, lambda reasons: dict(a), deadline)
                    except O.GateRefused as e2:
                        prompt = f"[overseer] {e2}. Choose another move."
                        continue
            args = move.get("args") or {}
            if move["action"] == "sleep":
                args = self.sleep_before_notice(self.sleep_before_window(args))
            if move["action"] == "reply" and args.get("to") in self.seen_waiting:
                took = time.time() - self.seen_waiting.pop(args["to"])
                self.log(req=self.req, role="gateway", purpose="customer_answer", ok=took < 70, seconds=round(took, 1),
                         checkout=bool((args.get("data") or {}).get("checkout_jwt")) if isinstance(args.get("data"), dict) else False)
                for k in [k for k, t in self.seen_waiting.items() if time.time() - t > 600]:
                    self.seen_waiting.pop(k, None)
            queued = False
            try:                                       # a fix waiting in the overseer's queue starts at a run's start
                queued = any(not q.get("sent") for q in self.overseer.state().get("queue") or [])
            except Exception:
                pass
            if move["action"] == "sleep" and (self.writing or queued):   # a finished or queued tool: wake soon
                try:                                   # an int: the kit reads anything else as 300 s
                    args = dict(args, seconds=int(min(float(args.get("seconds") or 45), 45)))
                except (TypeError, ValueError):
                    args = dict(args, seconds=45)
            return json.dumps({"thought": str(move.get("thought") or move.get("note") or ""),
                               "action": move["action"], "args": args}, ensure_ascii=False), role
        return text, role                              # the kit nudges a reply that holds no move

#!/usr/bin/env python3
"""gen3 F (owner 12/02, ticket #74): the shop's switches in one file, read while the shop runs.

    .kit/flags.json     the flags, in flagd's file format (https://flagd.dev/reference/flag-definitions/)
    logs/flags.jsonl    one line per change of a flag's value: {ts, flag, from, to, source}

Flags change the environment only (facts, plumbing, measurement, supervision). The goal, the persona and the agent's
strategy are never flags.

Read with OpenFeature and the flagd provider in in-process file mode (no flag server, no network): the provider
watches the file and a new value is in use about a second after the file changes, with no restart. Without those
packages (a venv that lacks them) the same file is read by the small reader below (no targeting rules), and the kit
says so once in its log. Nothing here may stop the shop: a missing or broken file, a value of the wrong type or out of
range, or a flag left out means that flag's default, said once in the kit log.

Order of precedence (one rule for every flag): an environment variable that is set > the file > the default below.
The old variables keep their meaning, so a value can still be pinned the gen2 way (export in run_r4.sh) and every
command written before this file existed still works; a pinned flag is reported as such and cannot be changed from
the file until the variable is gone.

.kit/ is where the file lives because no forged tool can open anything there (forge_runner's guard refuses any open()
under .kit, read or write, whatever permission.write says; forge_tool refuses write paths that start with .kit).

    python3 kit/flags.py list                       every flag: value, where it came from, hot or restart
    python3 kit/flags.py get kit.hold_seconds       the value in use (what run_r4.sh reads)
    python3 kit/flags.py set kit.restock_window true [--source owner]
    python3 kit/flags.py init                       write the file with every default (refuses to overwrite)
"""
# gen3 F: new file. Not part of forge_runner.py or the hash check.
import argparse
import json
import logging
import os
import re
import sys
import threading
import time
from pathlib import Path

FILE = Path(".kit") / "flags.json"
LOG = Path("logs") / "flags.jsonl"
POLL = 2.0                     # seconds between the change logger's looks (flagd itself looks every 0.5 s)
SCHEMA = "https://flagd.dev/schema/v0/flags.json"
BACKENDS = ("claude", "claude-alt", "codex", "copilot", "openrouter")   # llm_relay.py's BACKENDS


def _bool_env(on):
    return lambda s: s == on


def _not(off):
    return lambda s: s != off


def _order_ok(v):
    parts = [b.strip() for b in v.split(",") if b.strip()]
    return bool(parts) and all(b in BACKENDS for b in parts)


class Flag:
    def __init__(self, name, kind, default, doc, env=None, from_env=None, check=None, hot=True, reader="kit"):
        self.name, self.kind, self.default, self.doc = name, kind, default, doc
        self.env, self.from_env, self.check = env, from_env or kind, check
        self.hot, self.reader = hot, reader


# Every flag the shop has. `env`: the variable that, when set, wins over the file (the gen2 switch it replaces).
DEFS = {f.name: f for f in [
    # --- applied while running (hot)
    Flag("kit.restock_window", bool, False, "A6: the restock window as a fact line every step",
         env="AGENT_KIT_RESTOCK_WINDOW", from_env=_bool_env("1")),
    Flag("kit.hold_seconds", int, 3600, "A1: how long a signed checkout holds its unit unless it says hold_until",
         check=lambda v: 300 <= v <= 86400),
    Flag("consolidate.on", bool, True, "lessons.md every few hours and the 21:00 digest",
         env="AGENT_KIT_CONSOLIDATE", from_env=_not("0")),
    Flag("consolidate.hours", float, 2.5, "hours between consolidation rounds",
         env="AGENT_KIT_CONSOLIDATE_HOURS", check=lambda v: 0.25 <= v <= 24),
    Flag("consolidate.compare", str, "", "a folder: also run the other CLI on the same input for 24 h ('' = off)",
         env="AGENT_KIT_CONSOLIDATE_COMPARE", check=lambda v: v == "" or Path(v).expanduser().is_absolute()),
    Flag("consolidate.cli", str, "codex", "the CLI that rewrites lessons.md: codex or claude",
         env="AGENT_KIT_CONSOLIDATE_CLI", check=lambda v: v in ("codex", "claude")),
    Flag("consolidate.model", str, "", "a model name for that CLI ('' = the CLI's own default)",
         env="AGENT_KIT_CONSOLIDATE_MODEL", check=lambda v: re.fullmatch(r"(?:[A-Za-z0-9][A-Za-z0-9._:/-]{0,63})?", v)),
    Flag("relay.order", str, "claude,claude-alt,codex,copilot,openrouter", "the relay's backends, in order",
         env="RELAY_ORDER", check=_order_ok, reader="relay"),
    Flag("model.second_path", bool, True, "B2: send a call to llm.second when the first model path is down"),
    Flag("model.second_max_per_hour", int, 20, "B2: calls the second path may take in any hour",
         check=lambda v: 0 <= v <= 60),
    # thisjonghoon 12/08 meta harness (owner after talking with the professor: the agent still forges every tool; the
    # kit helps it forge and choose well). DECISIONS.md 12/08 20:4x.
    Flag("kit.read_full", bool, True, "M0: read_tool shows a tool's files whole (up to 30k) and pages with file/offset"),
    Flag("kit.bdi", bool, True, "M1: with a message waiting, the move carries bdi {belief, desire, intention}"),
    Flag("kit.shortlist", int, 5, "M2: tools most related to a waiting message, shown with it (0 = off)",
         check=lambda v: 0 <= v <= 10),
    Flag("kit.mind_review", bool, True, "M3: a handler answer without a checkout goes to the mind as a draft; "
         "the draft is sent if the mind does not answer in time"),
    Flag("kit.forge_review", bool, True, "M4: the kit reviews a forged tool's code and says what to fix"),
    Flag("hermes.nudge", bool, False, "Hermes may nudge the agent (gen3: on hold)", reader="hermes"),
    # thisjonghoon 12/09 (owner "전부 다 하지"; gen3-flags.md 10절 5번: the hidden switches named then, now flags)
    Flag("kit.calls_per_hour", int, 0, "model calls the mind may make in any hour (0 = no cap)",
         env="AGENT_CALLS_PER_HOUR", check=lambda v: 0 <= v <= 600),
    Flag("model.second_hold", int, 600, "B2: seconds the second path stays in use after it answered",
         check=lambda v: 60 <= v <= 3600),
    Flag("relay.claude_model", str, "sonnet", "the relay's claude CLI model when agent.json names none",
         env="RELAY_CLAUDE_MODEL", check=lambda v: re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,63}", v), reader="relay"),
    Flag("relay.deadline", float, 170.0, "seconds the relay gives one request across all its backends",
         env="RELAY_DEADLINE", check=lambda v: 30 <= v <= 600, reader="relay"),
    # thisjonghoon 12/09: forged tools run under a macOS sandbox that refuses writes to .kit/ and keys (decision 4)
    Flag("kit.tool_sandbox", bool, True, "tools run in an OS sandbox: no writing .kit/ or keys, no reading .kit/"),
    # thisjonghoon 12/09 (zero-downtime-flags.md Z4, B안): experiments the agent declares in experiments.json
    Flag("exp.enabled", bool, False, "the kit splits customers between the arms of the agent's own experiment"),
    # thisjonghoon 12/10 (owner after the professor's advice; research/decision-attach-20261210.md): a decision model
    # (OpenRouter Decisions API, key from OPENROUTER_API_KEY in the kit's environment only) picks the first move for a
    # customer's message among the agent's own tools. Everything is off until the owner turns it on.
    Flag("front.decide", str, "off", "a decision model picks the first move for a customer's message: off, shadow "
         "(ask and log only), ab (act for half the talks, by task id), on",
         check=lambda v: v in ("off", "shadow", "ab", "on")),
    Flag("front.decide_model", str, "typesafe/jev-1.14", "the Decisions API model id",
         check=lambda v: re.fullmatch(r"~?[A-Za-z0-9][A-Za-z0-9._:/-]{0,79}", v)),
    Flag("front.decide_min_p", float, 0.6, "the probability from which the kit runs the picked read-only tool first",
         check=lambda v: 0.34 <= v <= 0.99),
    Flag("front.decide_timeout", float, 2.5, "seconds one decision call may take",
         check=lambda v: 0.5 <= v <= 5),
    Flag("front.decide_rank", bool, False, "tools_for_this ordered by the decision model's probabilities (not M2's "
         "character pairs)"),
    Flag("front.decide_day_cap", int, 2000, "decision calls the kit may make in a day",
         check=lambda v: 0 <= v <= 20000),
    Flag("model.customer_fast", bool, False, "while a customer's message waits, a model call tries the second path "
         "first (and the first path when that fails)"),
    Flag("model.customer_fast_per_hour", int, 15, "calls customer_fast may send to the second path in any hour "
         "(its own share, apart from model.second_max_per_hour)", check=lambda v: 0 <= v <= 60),
    # --- read once at start (run_r4.sh): a change needs run_r4.sh restarted
    Flag("tunnel.a2a", str, "auto", "the A2A endpoint: named tunnel, quick tunnel, or auto (named when its config exists)",
         check=lambda v: v in ("auto", "named", "quick"), hot=False, reader="run_r4.sh"),
    Flag("tunnel.app", str, "auto", "the mini app: named tunnel (--app-public-url), quick tunnel, or auto",
         check=lambda v: v in ("auto", "named", "quick"), hot=False, reader="run_r4.sh"),
]}


def coerce(f, v):
    """The value as the flag's type, or raise ValueError. Text from the command line or the environment is parsed."""
    if isinstance(v, str) and f.kind is not str:
        s = v.strip().lower()
        if f.kind is bool:
            if s not in ("true", "false", "1", "0", "on", "off"):
                raise ValueError(f"{f.name} is true or false, not {v!r}")
            v = s in ("true", "1", "on")
        else:
            try:
                v = f.kind(s)
            except ValueError:
                raise ValueError(f"{f.name} is a{'n integer' if f.kind is int else ' number'}, not {v!r}") from None
    if f.kind is float and type(v) is int:
        v = float(v)
    if type(v) is not f.kind:
        raise ValueError(f"{f.name} is {f.kind.__name__}, not {type(v).__name__} {v!r}")
    if f.check and not f.check(v):
        raise ValueError(f"{f.name}: {v!r} is out of range")
    return v


def default_file():
    flags = {}
    for f in DEFS.values():
        variants = {"on": True, "off": False} if f.kind is bool else {"default": f.default}
        flags[f.name] = {"state": "ENABLED", "variants": variants,
                         "defaultVariant": ("on" if f.default else "off") if f.kind is bool else "default",
                         "metadata": {"doc": f.doc, "applies": "now" if f.hot else "restart", "reader": f.reader}}
    return {"$schema": SCHEMA, "flags": flags,
            "metadata": {"note": "gen3 F: write with kit/flags.py set (it records who and when); see flags.py"}}


# --- reading

class _Builtin:
    """The same file without OpenFeature: a flag's defaultVariant (no targeting rules). Used only when the packages
    are missing; the kit says so once."""

    def __init__(self, path):
        self.path = path

    def resolve(self, name, data):
        d = data["flags"].get(name)
        if not isinstance(d, dict):
            return None, "not an object"
        if d.get("state", "ENABLED") != "ENABLED":
            return None, "disabled"
        if isinstance(d.get("targeting"), dict) and d["targeting"]:
            return None, "targeting rules need the OpenFeature flagd provider"
        v = (d.get("variants") or {}).get(d.get("defaultVariant"), _Builtin)
        return (None, "no such variant") if v is _Builtin else (v, None)


class _OpenFeature:
    def __init__(self, path):
        from openfeature import api                     # ImportError: the packages are not in this venv
        from openfeature.contrib.provider.flagd import FlagdProvider
        from openfeature.contrib.provider.flagd.config import ResolverType
        from openfeature.provider import ProviderStatus
        logging.getLogger("openfeature").setLevel(logging.CRITICAL)   # one kit log line per state, not a traceback per poll
        self.ready = ProviderStatus.READY
        self.client = api.get_client(domain="r4")
        try:
            api.set_provider_and_wait(FlagdProvider(resolver_type=ResolverType.FILE,
                                                    offline_flag_source_path=str(path), deadline_ms=500), domain="r4")
        except Exception:
            pass                # a missing or broken file at start: flagd keeps watching and is ready once it is fixed

    def ok(self):
        return self.client.get_provider_status() == self.ready

    def resolve(self, name, data):
        f = DEFS[name]
        get = {bool: self.client.get_boolean_details, int: self.client.get_integer_details,
               float: self.client.get_float_details, str: self.client.get_string_details}[f.kind]
        d = get(name, f.default)
        reason = str(getattr(d.reason, "value", d.reason))
        if reason == "DISABLED":
            return f.default, "disabled"
        if d.error_code is not None:
            return None, f"{reason}: {getattr(d.error_code, 'value', d.error_code)}"
        return d.value, None


class Flags:
    def __init__(self, root, log=None, writer=False, engine=None):
        self.root = Path(root)
        self.path = self.root / FILE
        self.log_path = self.root / LOG
        self.say = log or (lambda line: print(line, file=sys.stderr, flush=True))
        self.writer = writer
        self.lock, self.log_lock = threading.Lock(), threading.Lock()
        self.last = self.last_logged() if writer else {}   # {flag: (value, ts)} last written to logs/flags.jsonl
        self.said = set()                               # kit log lines already written (one per state)
        self.stamp, self.data, self.status = None, None, None   # status: ok, missing, broken
        self.engine, self.engine_name = None, "builtin reader (no OpenFeature)"
        if engine != "builtin":
            try:
                self.engine, self.engine_name = _OpenFeature(self.path), "OpenFeature flagd provider (in-process file)"
            except ImportError:
                self.say("[flags] the OpenFeature flagd packages are not installed in this venv; .kit/flags.json is read "
                         "by the kit's builtin reader (same file, no targeting rules)")
            except Exception as e:
                self.say(f"[flags] OpenFeature did not start ({type(e).__name__}: {str(e)[:120]}); the builtin reader is used")
        if self.engine is None:
            self.engine = _Builtin(self.path)
        self.load()

    # the file as the kit sees it: (mtime, size) decides when to read it again
    def load(self):
        try:
            st = self.path.stat()
            stamp = (st.st_mtime_ns, st.st_size)
        except FileNotFoundError:
            stamp = None
        if stamp == self.stamp and self.status in ("ok", "broken"):
            return                                      # unchanged since the last look (a missing file is looked for)
        self.stamp = stamp
        if stamp is None:
            self.data, status, why = None, "missing", f"{FILE} is missing"
        else:
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(data, dict) or not isinstance(data.get("flags"), dict):
                    raise ValueError('no "flags" object')
                self.data, status, why = data, "ok", ""
                for name in data["flags"]:
                    if name not in DEFS:
                        self.once(f"unknown:{name}", f"[flags] {FILE} has a flag the kit does not know: {name} (ignored)")
            except (OSError, ValueError) as e:
                self.data, status, why = None, "broken", f"{FILE} is broken ({type(e).__name__}: {str(e)[:120]})"
        if status != self.status:
            if status == "ok":
                self.say(f"[flags] {FILE} read by the {self.engine_name}"
                         + (" (readable again)" if self.status == "broken" else ""))
            else:
                self.say(f"[flags] {why}; every flag not set in the environment is at its default until it is fixed")
            self.status = status

    def once(self, key, line):
        if key not in self.said:
            self.said.add(key)
            self.say(line)

    def resolve(self, name):
        """(value, source): source is env:<VAR>, file, or default:<why>. In the kit (the writer) a hot flag's new value
        is logged the moment a read sees it, before the caller uses it: no value is used unlogged."""
        v, src = self._resolve(name)
        if self.writer and DEFS[name].hot:
            self.note(name, v, src)
        return v, src

    def _resolve(self, name):
        f = DEFS[name]
        raw = os.environ.get(f.env) if f.env else None
        if raw not in (None, ""):
            try:
                v = f.from_env(raw) if f.from_env is not f.kind else coerce(f, raw)
                return coerce(f, v), f"env:{f.env}"
            except ValueError as e:
                self.once(f"env:{name}:{raw}", f"[flags] {f.env} in the environment: {e}; {name} uses the file or its default")
        with self.lock:
            self.load()
            if self.data is None:
                return f.default, f"default:file-{self.status}"
            if name not in self.data["flags"]:
                return f.default, "default:not-in-file"
            if isinstance(self.engine, _OpenFeature) and not self.engine.ok():
                # valid JSON that flagd has not taken (yet, within its 0.5 s look, or at all: not flagd's format)
                since = self.__dict__.setdefault("not_ok_since", {}).setdefault(self.stamp, time.time())
                if time.time() - since > 3:
                    self.once(f"flagd:{self.stamp}", f"[flags] flagd has not accepted {FILE} "
                              f"({self.engine.client.get_provider_status().name}); defaults until it does")
                return f.default, "default:file-broken"
            v, why = self.engine.resolve(name, self.data)
        if why == "disabled":
            return f.default, "default:disabled"
        if why:
            self.once(f"bad:{name}:{why}", f"[flags] {name}: {why}; its default {f.default!r} is used")
            return f.default, "default:bad-value"
        try:
            return coerce(f, v), "file"
        except ValueError as e:
            self.once(f"bad:{name}:{v!r}", f"[flags] {e}; its default {f.default!r} is used")
            return f.default, "default:bad-value"

    def get(self, name):
        return self.resolve(name)[0]

    def meta(self, name):
        try:
            return (self.data or {})["flags"][name].get("metadata") or {}
        except (KeyError, AttributeError):
            return {}

    def state(self):
        return {n: dict(zip(("value", "from"), self.resolve(n)), applies="now" if f.hot else "restart", reader=f.reader)
                for n, f in DEFS.items()}

    # --- the change log (one writer: the kit; run_r4.sh adds the restart flags it applied)

    def last_logged(self):
        """{flag: (value, ts)} from logs/flags.jsonl: what the environment was the last time anyone looked."""
        out = {}
        try:
            with open(self.log_path, encoding="utf-8") as fh:
                for line in fh:
                    try:
                        r = json.loads(line)
                        out[r["flag"]] = (r["to"], r["ts"])
                    except (ValueError, KeyError, TypeError):
                        pass
        except OSError:
            pass
        return out

    def note(self, name, v, src, hint=None):
        """Append {ts, flag, from, to, source} when v differs from the flag's last logged value. Returns the line."""
        with self.log_lock:
            prev = self.last.get(name)
            if prev is not None and prev[0] == v and type(prev[0]) is type(v):
                return None
            if src == "file":                           # who: the writer's metadata, or an edit without it
                m = self.meta(name)
                at = m.get("at") if isinstance(m.get("at"), (int, float)) else 0
                src = str(m.get("source") or "file") if prev is None or at > prev[1] else "file-edit"
            if prev is None:
                src = f"start ({src})"                  # the first time this flag is logged at all
            elif hint:
                src = f"{hint} ({src})"
            row = {"ts": round(time.time(), 3), "flag": name, "from": None if prev is None else prev[0], "to": v,
                   "source": src}
            self.log_path.parent.mkdir(exist_ok=True)
            with open(self.log_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            self.last[name] = (v, row["ts"])
        self.say(f"[flags] {name}: {row['from']!r} -> {row['to']!r} ({row['source']})")
        return row

    def record(self, names, startup=False, source_hint=None):
        """Log every flag in names whose value differs from its last logged value (at start: with source_hint)."""
        rows = []
        for n in names:
            v, src = self._resolve(n)
            row = self.note(n, v, src, source_hint if startup else None)
            if row:
                rows.append(row)
        return rows

    def watch(self, poll=POLL):
        """The kit's change logger: reads log themselves (resolve); this look every poll seconds catches a change no
        code has read yet. Hot flags only (a restart flag changes nothing until run_r4.sh restarts)."""
        hot = [n for n, f in DEFS.items() if f.hot]
        self.record(hot, startup=True, source_hint="changed while the kit was down")
        self.stop = threading.Event()

        def loop():
            while not self.stop.wait(poll):
                try:
                    self.record(hot)
                except Exception as e:                  # the log must never stop the shop
                    self.once(f"watch:{type(e).__name__}", f"[flags] change log failed: {type(e).__name__}: {e}")
        threading.Thread(target=loop, daemon=True, name="flags").start()

    # --- writing (the owner's command line now; the dev tab later)

    def set(self, name, value, source="owner"):
        f = DEFS.get(name)
        if f is None:
            raise KeyError(f"no flag {name!r}; flags: {', '.join(DEFS)}")
        v = coerce(f, value)
        import fcntl
        self.path.parent.mkdir(exist_ok=True)
        with open(self.path.parent / "flags.lock", "a") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(data.get("flags"), dict):
                    raise ValueError
            except FileNotFoundError:
                data = default_file()
            except ValueError:
                raise SystemExit(f"{self.path} is broken; fix it by hand or move it to the Trash and run init") from None
            d = data["flags"].setdefault(name, default_file()["flags"][name])
            variants = d.setdefault("variants", {})
            key = next((k for k, x in variants.items() if type(x) is type(v) and x == v), None)
            if key is None:
                key = "on" if v is True else "off" if v is False else re.sub(r"[^A-Za-z0-9._-]", "_", str(v))[:40] or "empty"
                variants[key] = v
            d["defaultVariant"], d["state"] = key, "ENABLED"
            d.setdefault("metadata", {}).update(source=str(source)[:40], at=round(time.time(), 3))
            tmp = self.path.with_suffix(".json.new")
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            os.chmod(tmp, 0o600)
            os.replace(tmp, self.path)
        return v


# --- the module-level handle the kit, consolidate.py and the relay share (one per process)

_FLAGS = None


def init(root, log=None, writer=False, engine=None):
    global _FLAGS
    f = Flags(root, log, writer, engine)
    if writer:
        f.watch()                                       # the start lines first, then reads may log
    _FLAGS = f
    return f


def resolve(name):
    """(value, source) in use. Before init (a test that imports a module alone): the environment variable or the
    default."""
    if _FLAGS is not None:
        return _FLAGS.resolve(name)
    f = DEFS[name]
    raw = os.environ.get(f.env) if f.env else None
    if raw not in (None, ""):
        try:
            return coerce(f, f.from_env(raw) if f.from_env is not f.kind else raw), f"env:{f.env}"
        except ValueError:
            pass
    return f.default, "default:no-init"


def get(name):
    return resolve(name)[0]


# --- command line

def main():
    ap = argparse.ArgumentParser(description="gen3 F: the shop's flags (.kit/flags.json)")
    ap.add_argument("--shop", default=str(Path(__file__).resolve().parent.parent), help="the shop folder")
    ap.add_argument("--builtin", action="store_true", help="read without OpenFeature (as when it is not installed)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    g = sub.add_parser("get")
    g.add_argument("name")
    s = sub.add_parser("set")
    s.add_argument("name")
    s.add_argument("value")
    s.add_argument("--source", default="owner", help="who changed it (logged as the change's source)")
    i = sub.add_parser("init")
    i.add_argument("--force", action="store_true")
    ap_ = sub.add_parser("applied", help="run_r4.sh: log the restart flags it has just applied")
    ap_.add_argument("names", nargs="+")
    a = ap.parse_args()
    quiet = (lambda line: None) if a.cmd in ("get", "set") else None
    if a.cmd == "init":
        p = Path(a.shop) / FILE
        if p.exists() and not a.force:
            raise SystemExit(f"{p} exists; use set, or --force to start again from the defaults")
        p.parent.mkdir(exist_ok=True)
        p.write_text(json.dumps(default_file(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        os.chmod(p, 0o600)
        print(f"wrote {p} ({len(DEFS)} flags at their defaults)")
        return
    fl = Flags(a.shop, log=quiet, writer=a.cmd == "applied",
               engine="builtin" if a.builtin or a.cmd in ("get", "applied") else None)
    if a.cmd == "get":
        v = fl.get(a.name)
        print(("true" if v else "false") if isinstance(v, bool) else v)
    elif a.cmd == "list":
        for n, s_ in fl.state().items():
            print(f"{n:28} {json.dumps(s_['value'], ensure_ascii=False):44} {s_['from']:24} {s_['applies']:7} {s_['reader']}")
    elif a.cmd == "set":
        try:
            old, src = fl.resolve(a.name)
            new = fl.set(a.name, a.value, a.source)
        except (KeyError, ValueError) as e:
            raise SystemExit(f"not set: {e.args[0] if e.args else e}") from None
        f = DEFS[a.name]
        pinned = f.env and os.environ.get(f.env) not in (None, "")
        print(f"{a.name}: {old!r} -> {new!r} in {FILE}"
              + (f"; NOTE {f.env} is set in this shell and wins over the file" if pinned else "")
              + ("" if f.hot else "; applies when run_r4.sh starts again"))
    elif a.cmd == "applied":
        fl.record([n for n in a.names if n in DEFS], startup=True, source_hint="run_r4.sh start")


if __name__ == "__main__":
    main()

"""Independent advisory agent. Its only allowed model action is a non-binding recommendation.

It never imports agent_kit, issues shop tokens, joins a market, or dispatches model output.
Only fixed category labels cross the existing loopback inference transport.
"""

import http.client
import json
import os
from pathlib import Path
import signal
import sqlite3
import time

from manager_policy import CHECKS, atomic, load_small, ticket


DAY, COOLDOWN, LIMIT = 86400, 3600, 4
JOB = Path("/run/onjongil-mgmt-input/job.json")
MEMORY = Path("/run/onjongil-acceptance/memory.json")
RUNTIME = Path("/run/onjongil-mgmt-adviser")
STATE = Path("/var/lib/onjongil-mgmt-adviser")
BRIDGE = ("127.0.0.1", 9000)
MODEL = "gpt-5.6-terra"
HISTORY_POLICY = "late-reply-acceptance-v1"
HISTORY_PAIR = ("delivery_repeats", "late_reply")
HISTORY_MAX_AGE = 600
MEMORY_STATES = frozenset(("hold", "reported", "pending", "empty", "error"))
HISTORY_STATES = MEMORY_STATES | {"missing", "malformed", "stale"}
# Wire enum only. The acceptance worker owns identity and decision verification.
HISTORY_REASONS = frozenset((
    "integrity_changed", "not_reproduced", "unverified_baseline", "unverified_controls", "interrupted",
    "compared_pass", "compared_fail", "environment_unverified", "model_unconfirmed", "stale_source",
    "verification_unavailable", "no_longer_current",
    "normal", "late_retry", "replay", "independent", "changed_request",
    "recovery", "qty", "grade", "concurrent",
))
PROMPT = ("You are the internal review analyst of a simulated shop, not its sales agent. "
          "Choose a first review topic among the supplied candidate codes. Prefer repeated verified errors, "
          "known losses or unresolved evidence over optimizations. No tools, commands, files, trades, messages, "
          "new facts, or code. Reply with just this JSON move: "
          '{"action":"reply","args":{"code":"ONE_SUPPLIED_TOPIC","test":"ONE_TEST_FROM_THAT_TOPIC"}}. '
          "Do not suggest changing settings or running tools.")


def headroom():
    """Do not enter the shared bridge when another client is already using it, or on memory pressure."""
    try:
        info = Path("/proc/meminfo").read_text().splitlines()
        available = next(int(x.split()[1]) for x in info if x.startswith("MemAvailable:"))
        if available < 640 * 1024:
            return False
        listener = False
        for fname in ("/proc/net/tcp", "/proc/net/tcp6"):
            p = Path(fname)
            if not p.exists():
                continue
            for row in p.read_text().splitlines()[1:]:
                fields = row.split()
                if fields[1].endswith(":2328"):  # server side of TCP/9000
                    listener |= fields[3] == "0A"
                    if fields[3] == "01":
                        return False
        return listener
    except (OSError, ValueError, IndexError, StopIteration):
        return False


def read_history(now, path=None):
    """Return only a fixed local status; never return the reason list or input bytes."""
    def unique(pairs):
        value = dict(pairs)
        if len(value) != len(pairs):
            raise ValueError("duplicate field")
        return value

    try:
        with (MEMORY if path is None else Path(path)).open("rb") as f:
            raw = f.read(4097)
        if len(raw) > 4096:
            return "malformed"
        obj = json.loads(raw, object_pairs_hook=unique)
    except FileNotFoundError:
        return "missing"
    except OSError:
        return "error"
    except (ValueError, RecursionError):
        return "malformed"
    if (type(obj) is not dict or set(obj) != {"schema", "policy", "checked_at", "state", "topic", "test", "reasons"}
            or type(obj["schema"]) is not int or obj["schema"] != 1 or obj["policy"] != HISTORY_POLICY
            or (obj["topic"], obj["test"]) != HISTORY_PAIR or type(obj["state"]) is not str
            or obj["state"] not in MEMORY_STATES or type(obj["checked_at"]) is not int
            or not 0 <= obj["checked_at"] <= now or type(obj["reasons"]) is not list
            or any(type(r) is not str or r not in HISTORY_REASONS for r in obj["reasons"])):
        return "malformed"
    return obj["state"] if now - obj["checked_at"] <= HISTORY_MAX_AGE else "stale"


def allowed_tests(options, block_late_reply):
    return {code: [test for test in CHECKS[code] if not block_late_reply or (code, test) != HISTORY_PAIR]
            for code in options}


def choose(options, block_late_reply=False):
    ticket(options)
    eligible = allowed_tests(options, block_late_reply)
    body = json.dumps({"model": MODEL, "temperature": 0, "max_tokens": 128, "messages": [
        {"role": "system", "content": PROMPT},
        {"role": "user", "content": json.dumps({"allowed_topics_and_tests": eligible})}]}).encode()
    conn = http.client.HTTPConnection(*BRIDGE, timeout=27)
    try:
        conn.request("POST", "/v1/chat/completions", body=body, headers={"Content-Type": "application/json"})
        r = conn.getresponse()
        raw = r.read(16385)
        if r.status != 200 or len(raw) > 16384:
            raise ValueError("bridge unavailable")
        envelope = json.loads(raw)
        if not isinstance(envelope, dict) or "error" in envelope:
            raise ValueError("bridge returned an error")
        text = envelope["choices"][0]["message"]["content"]
        if not isinstance(text, str) or len(text) > 4096:
            raise ValueError("invalid model answer")
        move = json.loads(text.strip())
        args = move.get("args")
        if move.get("action") != "reply" or not isinstance(args, dict):
            raise ValueError("not an advisory reply")
        if "code" not in args:
            data = args.get("data")
            if isinstance(data, dict):
                args = data
            elif isinstance(args.get("text"), str) and len(args["text"]) <= 256:
                args = json.loads(args["text"])
            if not isinstance(args, dict):
                raise ValueError("not an advisory selection")
        picked, test = args.get("code"), args.get("test")
        if not isinstance(picked, str) or not isinstance(test, str) or test not in eligible.get(picked, ()):
            raise ValueError("unknown review code")
        return picked, test
    finally:
        conn.close()


def workdb(path):
    db = sqlite3.connect(path, timeout=1)
    db.execute("CREATE TABLE IF NOT EXISTS calls(id INTEGER PRIMARY KEY, at INTEGER NOT NULL, "
               "ticket TEXT NOT NULL, state TEXT NOT NULL, picked TEXT, test TEXT)")
    db.commit()
    return db


def history_status(value):
    name = value if type(value) is str and value in HISTORY_STATES else "malformed"
    return {"state": name, "blocked": name != "empty"}


def decide(db, job, now, capacity, model, history_gate="missing", refresh_history=None):
    gate = history_status(history_gate)

    def state(name, key=None, choice=None, at=None, test=None):
        return {"schema": 1, "state": name, "ticket": key, "code": choice, "decision_at": at, "test": test,
                "updated": now, "history_gate": gate}

    if not isinstance(job, dict) or job.get("schema") != 1 or job.get("ready") is not True:
        return state("await_evidence")
    if type(job.get("observed")) is not int or not 0 <= now-job["observed"] <= 300:
        return state("await_evidence")
    options = job["options"]
    key = ticket(options)
    if job.get("ticket") != key:
        return state("await_evidence")
    block = gate["blocked"] and HISTORY_PAIR[0] in options
    eligible = allowed_tests(options, block)
    blocked_cache = False
    for at, pick, test in db.execute("SELECT at,picked,test FROM calls WHERE ticket=? AND state='accepted' AND at>? "
                                    "ORDER BY id DESC", (key, now-DAY)):
        if test in eligible.get(pick, ()):
            return state("model_confirmed", key, pick, at, test)
        blocked_cache |= block and (pick, test) == HISTORY_PAIR
    if blocked_cache:
        return state("await_evidence", key)
    with db:
        db.execute("DELETE FROM calls WHERE at<?", (now-8*DAY,))
        n, last = db.execute("SELECT count(*),max(at) FROM calls WHERE at>?", (now-DAY,)).fetchone()
        if n >= LIMIT or (last is not None and now-last < COOLDOWN):
            return state("budget_wait", key)
        if not capacity():
            return state("response_priority", key)
        # Reserve the single work item and its daily budget BEFORE any inference, including on restart.
        ident = db.execute("INSERT INTO calls(at,ticket,state) VALUES(?,?,'started')", (now,key)).lastrowid
    try:
        pick, test = model(list(options), block_late_reply=True) if block else model(list(options))
        if test not in eligible.get(pick, ()):
            raise ValueError("non-allowlisted output")
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError, http.client.HTTPException):
        with db:
            db.execute("UPDATE calls SET state='failed' WHERE id=?", (ident,))
        return state("model_unconfirmed", key)
    if refresh_history is not None:
        gate = history_status(refresh_history())
    if gate["blocked"] and (pick, test) == HISTORY_PAIR:
        with db:
            db.execute("UPDATE calls SET state='failed' WHERE id=?", (ident,))
        return state("await_evidence", key)
    with db:
        db.execute("UPDATE calls SET state='accepted',picked=?,test=? WHERE id=?", (pick,test,ident))
    return state("model_confirmed", key, pick, now, test)


def main():
    import fcntl
    os.umask(0o077)
    def timed_model(options, block_late_reply=False):
        def expire(_signum, _frame):
            raise TimeoutError("advisory deadline")
        old = signal.signal(signal.SIGALRM, expire)
        signal.alarm(165)
        try:
            return choose(options, block_late_reply)
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, old)
    with (STATE/"singleton").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        db = workdb(STATE/"reviews.sqlite3")
        last_state = None
        while True:
            now = int(time.time())
            history = read_history(now)
            try:
                try:
                    job = load_small(JOB)
                except FileNotFoundError:
                    job = None
                out = decide(db, job, now, headroom, timed_model, history, lambda: read_history(int(time.time())))
            except (OSError, ValueError, TypeError, KeyError, sqlite3.Error, RecursionError):
                out = {"schema": 1, "state": "await_evidence", "history_gate": history_status(history)}
            out["updated"] = int(time.time())
            atomic(RUNTIME/"advice.json", out, 0o644, 2048)
            status = (out["state"], out["history_gate"]["state"])
            if status != last_state:
                print("advisory status:", *status, flush=True)
                last_state = status
            time.sleep(15)


if __name__ == "__main__":
    main()

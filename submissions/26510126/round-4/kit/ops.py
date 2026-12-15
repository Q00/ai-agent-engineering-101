#!/usr/bin/env python3
"""thisjonghoon 12/09 (owner: "전부 다 하지"): the owner's operations on a running shop, in one file.

    Drain          restart without dropping a talk (research/zero-downtime-flags.md 1.4, Z1-Z3)
    reset          move the agent's memory and tools aside (gen3-flags.md 5절 초기화); logs/ never moves
    Switchback     A/B by time: one hot flag flips between values every N hours (gen3-flags.md 5절)
    Experiments    the agent's own A/B by customer (zero-downtime-flags.md 2절 B안, flag exp.enabled)
    file_task_store, load_histories, save_histories
                   A2A tasks and talk histories survive a restart (Z3)

Files: .kit/DRAIN (a request), .kit/drain-last.json (the last finished drain), .kit/switchback.json,
.kit/experiments-state.json, .kit/a2a-tasks.json, .kit/a2a-histories.json, .kit/archive/reset-<stamp>/,
logs/deploy.jsonl (one line per drain, start and reset). .kit/ is closed to the agent's tools (OS sandbox, 12/09).

Nothing here decides strategy. The agent declares its own experiment (experiments.json in its folder); the kit only
splits customers, passes the arm to the tools, and measures. The owner holds the switches.
"""
import base64
import hashlib
import json
import os
import shutil
import threading
import time
from pathlib import Path

DRAIN_CAP = 180                      # seconds; after this the kit lists what is left and keeps waiting (never cuts)
DRAIN_REPLY = "잠깐 문을 다시 여는 중이에요. 1분 뒤 같은 말씀 다시 해 주세요."
DRAIN_CHAT = "키트를 다시 여는 중이라 지금은 받지 못했어요. 1분 뒤 다시 보내 주세요."
RESET_ITEMS = ["notes.md", "notes-summary.md", "notes-archive.md", "lessons.md", "experiments.json", "digests",
               "tools", ".kit/lessons.ko.json", ".kit/digest-ko"]
EXP_MAX_ARMS, EXP_MAX_HOURS = 3, 72
KEEP_TASKS = 300


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".new")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def append_jsonl(path, row):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")


def kit_sha():
    try:
        return hashlib.sha256((Path(__file__).parent / "agent_kit.py").read_bytes()).hexdigest()[:12]
    except OSError:
        return None


# --- drain restart

class Drain:
    """A restart that waits until no talk is open. .kit/DRAIN asks for one (the app's 재시작 button, or by hand).

    While it is there: new A2A messages get their handler tool's answer, or DRAIN_REPLY at once (never the mind);
    app messages get DRAIN_CHAT; the mind starts a run only to answer messages that came before the drain. When no
    message waits, the mind is not running and no handler is running, the kit ends (after the reset, if asked) and
    run_r4.sh starts it again. Holds are not waited for: the customer pays on chain, .kit/holds.json stays, and the
    next kit's hold tick goes on (Z1). After DRAIN_CAP seconds the kit says what is left and keeps waiting; the owner
    may force it."""

    def __init__(self, root, log):
        self.root, self.log = Path(root), log
        self.file = self.root / ".kit" / "DRAIN"
        self.inflight, self.lock = 0, threading.Lock()
        self.capped = False

    def info(self):
        return read_json(self.file) if self.file.exists() else None

    def active(self):
        return self.file.exists()

    def request(self, by="owner", reset=False, force=False, why=""):
        info = self.info() or {"ts": round(time.time(), 3), "by": by, "why": str(why)[:200]}
        info["reset"] = bool(info.get("reset") or reset)
        info["force"] = bool(info.get("force") or force)
        write_json(self.file, info)
        self.log(f"[drain] asked by {by}" + (" (reset)" if info["reset"] else "") + (" (force)" if info["force"] else ""))
        return info

    def cancel(self, by="owner"):
        if not self.file.exists():
            return False
        info = self.info() or {}
        info.update(cancelled=round(time.time(), 3), cancelled_by=by)
        write_json(self.root / ".kit" / "drain-cancelled.json", info)
        os.replace(self.file, self.root / ".kit" / "drain-cancelled.request")
        self.capped = False
        self.log(f"[drain] cancelled by {by}")
        return True

    def enter(self):
        with self.lock:
            self.inflight += 1

    def leave(self):
        with self.lock:
            self.inflight -= 1

    def state(self, mind):
        info = self.info()
        waiting = mind.waiting() if mind is not None else []
        return {"active": info is not None, "since": (info or {}).get("ts"), "reset": (info or {}).get("reset", False),
                "force": (info or {}).get("force", False), "waiting": waiting,
                "mind_running": bool(getattr(mind, "running", False)), "handlers_running": self.inflight,
                "last": read_json(self.root / ".kit" / "drain-last.json")}

    def startup(self):
        """At kit start: a DRAIN left from a kit that died while draining is set aside (or this kit would end at once);
        a finished drain becomes one 'started' line with the gap it caused."""
        if self.file.exists():
            os.replace(self.file, self.root / ".kit" / "drain-stale.request")
            self.log("[drain] a drain request from before this start was set aside (.kit/drain-stale.request)")
        last = read_json(self.root / ".kit" / "drain-last.json")
        if last and not last.get("restarted"):
            gap = round(time.time() - float(last.get("ended") or time.time()), 1)
            last["restarted"], last["gap_s"] = round(time.time(), 3), gap
            write_json(self.root / ".kit" / "drain-last.json", last)
            append_jsonl(self.root / "logs" / "deploy.jsonl", {"ts": round(time.time(), 3), "event": "started",
                                                               "kit_sha": kit_sha(), "gap_s": gap})
            self.log(f"[drain] started again {gap} s after the drain ended")
        else:
            append_jsonl(self.root / "logs" / "deploy.jsonl", {"ts": round(time.time(), 3), "event": "started",
                                                               "kit_sha": kit_sha(), "gap_s": None})

    def check(self, mind):
        """Called about once a second by the kit's main loop. True: the kit should end now (everything is written)."""
        info = self.info()
        if info is None:
            return False
        waited = time.time() - float(info.get("ts") or time.time())
        waiting = mind.waiting()
        busy = bool(getattr(mind, "running", False)) or self.inflight > 0 or bool(waiting)
        if busy and not info.get("force"):
            if waited > DRAIN_CAP and not self.capped:
                self.capped = True
                left = {"waiting": waiting, "mind_running": bool(getattr(mind, "running", False)),
                        "handlers_running": self.inflight}
                write_json(self.root / ".kit" / "drain-wait.json", dict(left, ts=round(time.time(), 3)))
                self.log(f"[drain] still waiting after {int(waited)} s: {json.dumps(left, ensure_ascii=False)[:300]}; "
                         "nothing is cut; the owner may force it")
            return False
        moved = reset(self.root, self.log) if info.get("reset") else None
        last = dict(info, ended=round(time.time(), 3), drain_s=round(waited, 1), kit_sha=kit_sha(), moved=moved,
                    forced_with={"waiting": len(waiting), "mind_running": bool(getattr(mind, "running", False)),
                                 "handlers_running": self.inflight} if busy else None)
        write_json(self.root / ".kit" / "drain-last.json", last)
        append_jsonl(self.root / "logs" / "deploy.jsonl", {"ts": round(time.time(), 3), "event": "drained",
                                                           "drain_s": round(waited, 1), "kit_sha": kit_sha(),
                                                           "reset": bool(moved), "forced": busy})
        os.replace(self.file, self.root / ".kit" / "drain-done.request")
        self.log(f"[drain] done after {round(waited, 1)} s" + (f"; moved {len(moved)} items aside" if moved else "")
                 + "; the kit ends and run_r4.sh starts it again")
        return True


# --- reset (초기화): move, never delete; logs/ and keys stay

def reset_preview(root):
    root, out = Path(root), []
    for rel in RESET_ITEMS:
        p = root / rel
        if not p.exists():
            continue
        if p.is_dir():
            files = [f for f in p.rglob("*") if f.is_file()]
            out.append({"path": rel, "kind": "folder", "files": len(files), "bytes": sum(f.stat().st_size for f in files)})
        else:
            out.append({"path": rel, "kind": "file", "files": 1, "bytes": p.stat().st_size})
    return {"items": out, "to": ".kit/archive/reset-<시각>/",
            "stays": ["logs/ (채점 증거)", "지갑 키", ".kit/flags.json", "agent.json (goal·persona)", "card.json"]}


def reset(root, log):
    root = Path(root)
    dest = root / ".kit" / "archive" / time.strftime("reset-%Y%m%d-%H%M%S")
    moved = []
    for rel in RESET_ITEMS:
        p = root / rel
        if not p.exists():
            continue
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(p), str(target))
        moved.append(rel)
    (root / "tools").mkdir(exist_ok=True)
    append_jsonl(root / "logs" / "deploy.jsonl", {"ts": round(time.time(), 3), "event": "reset", "moved": moved,
                                                  "to": str(dest.relative_to(root))})
    log(f"[reset] moved {', '.join(moved) or 'nothing'} to {dest.relative_to(root)}")
    return moved


# --- switchback: one hot flag flips between values on a timer (A/B by time)

class Switchback:
    """.kit/switchback.json {flag, values: [a, b, ...], hours, start, until, by}. Every 20 s the kit puts the flag at
    values[int((now - start) / hours) % len(values)] (source "switchback"). At until it goes back to values[0] and the
    plan moves to .kit/switchback-last.json. metrics.py --by-flag splits the numbers by the flag's spans."""

    def __init__(self, root, flags_mod, log):
        self.root, self.flags, self.log = Path(root), flags_mod, log
        self.file = self.root / ".kit" / "switchback.json"

    def plan(self):
        return read_json(self.file)

    def set_plan(self, flag, values, hours, total_hours, by="owner"):
        f = self.flags.DEFS.get(flag)
        if f is None or not f.hot:
            raise ValueError(f"{flag} is not a flag that applies while running")
        vals = [self.flags.coerce(f, v) for v in values]
        if len(vals) < 2 or len(vals) > 4 or len(set(map(json.dumps, vals))) != len(vals):
            raise ValueError("2 to 4 different values")
        hours, total_hours = float(hours), float(total_hours)
        if not (0.25 <= hours <= 24) or not (hours * len(vals) <= total_hours <= 24 * 7):
            raise ValueError("each value 0.25-24 h, the whole plan at least one round and at most 7 days")
        now = time.time()
        p = {"flag": flag, "values": vals, "hours": hours, "start": round(now, 3), "until": round(now + total_hours * 3600, 3),
             "by": by}
        write_json(self.file, p)
        self.log(f"[switchback] {flag}: {vals} every {hours} h until {time.strftime('%m/%d %H:%M', time.localtime(p['until']))}")
        self.tick()
        return p

    def stop(self, by="owner"):
        p = self.plan()
        if not p:
            return None
        self._finish(p, f"stopped by {by}")
        return p

    def _finish(self, p, why):
        try:
            self.flags._FLAGS.set(p["flag"], p["values"][0], source="switchback")
        except Exception as e:
            self.log(f"[switchback] could not put {p.get('flag')} back: {e}")
        write_json(self.root / ".kit" / "switchback-last.json", dict(p, ended=round(time.time(), 3), why=why))
        os.replace(self.file, self.root / ".kit" / "switchback-done.json")
        self.log(f"[switchback] {p.get('flag')} back to {p['values'][0]!r} ({why})")

    def tick(self):
        p = self.plan()
        if not p or self.flags._FLAGS is None:
            return
        now = time.time()
        if now >= float(p["until"]):
            self._finish(p, "plan ended")
            return
        want = p["values"][int((now - float(p["start"])) // (float(p["hours"]) * 3600)) % len(p["values"])]
        if self.file_value(p["flag"]) != want:          # the file, not the resolved value: that lags up to ~0.5 s
            self.flags._FLAGS.set(p["flag"], want, source="switchback")

    def file_value(self, flag):
        try:
            f = (read_json(self.root / ".kit" / "flags.json", {}) or {})["flags"][flag]
            return f["variants"][f["defaultVariant"]]
        except (KeyError, TypeError):
            return object()                             # not in the file: always differs, so it is written

    def start(self):
        def loop():
            while True:
                try:
                    self.tick()
                except Exception as e:                    # never a reason for the shop to stop
                    self.log(f"[switchback] {type(e).__name__}: {e}")
                time.sleep(20)
        threading.Thread(target=loop, daemon=True, name="switchback").start()


# --- the agent's own experiment (B안): the agent declares, the kit splits and measures, the owner holds exp.enabled

def arm_of(exp_name, arms, customer):
    """The same customer always gets the same arm (a hash of the experiment's name and the customer's name)."""
    names = list(arms)
    h = int(hashlib.sha256(f"{exp_name}\0{customer or ''}".encode()).hexdigest(), 16)
    return names[h % len(names)]


class Experiments:
    """experiments.json in the shop folder (the agent writes it, like card.json):
        {"<name>": {"arms": {"<arm>": <value>, ...}, "hours": 48, "why": "..."}}
    One experiment at a time (the first one), 2-3 arms, at most 72 h, values are plain JSON (a number, text, true or
    false). With flag exp.enabled on, a handler tool call for a customer gets args.experiments = {name: {arm, value}}
    and a deferred message carries one line naming the arm; talk.jsonl rows get "arm". The kit closes it at its hours
    and says so; metrics.py --by-arm and the digest give the numbers back. Nothing here checks what the arms do: the
    kit's checkout checks apply to every arm the same."""

    def __init__(self, root, flags_mod, log, notice):
        self.root, self.flags, self.log, self.notice = Path(root), flags_mod, log, notice
        self.state_file = self.root / ".kit" / "experiments-state.json"
        self.said = set()

    def _say(self, key, line, to_agent=True):
        if key in self.said:
            return
        self.said.add(key)
        self.log(f"[exp] {line}")
        if to_agent:
            self.notice(line)

    def declared(self):
        d = read_json(self.root / "experiments.json")
        if not isinstance(d, dict) or not d:
            return None, None
        name, spec = next(iter(d.items()))
        if not isinstance(spec, dict) or not isinstance(spec.get("arms"), dict):
            return None, f"experiments.json: {name!r} needs arms {{name: value}}"
        arms = spec["arms"]
        if not (2 <= len(arms) <= EXP_MAX_ARMS):
            return None, f"experiments.json: {name!r} needs 2 to {EXP_MAX_ARMS} arms"
        if any(not isinstance(v, (int, float, str, bool)) or (isinstance(v, str) and len(v) > 200) for v in arms.values()):
            return None, f"experiments.json: {name!r} arm values are a number, short text, true or false"
        try:
            hours = float(spec.get("hours") or 24)
        except (TypeError, ValueError):
            return None, f"experiments.json: {name!r} hours is a number"
        if not (1 <= hours <= EXP_MAX_HOURS):
            return None, f"experiments.json: {name!r} hours is 1 to {EXP_MAX_HOURS}"
        if len(d) > 1:
            self._say(f"many:{','.join(d)}", f"experiments.json has {len(d)} experiments; only the first, {name!r}, runs")
        return {"name": str(name)[:60], "arms": arms, "hours": hours, "why": str(spec.get("why") or "")[:300]}, None

    def current(self):
        """The running experiment {name, arms, start, until} or None. Starts, restarts (a changed declaration) and
        closes it as time and the files say."""
        if not self.flags.get("exp.enabled"):
            return None
        spec, err = self.declared()
        if err:
            self._say("err:" + err, err)
            return None
        if spec is None:
            return None
        digest = hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()[:12]
        st = read_json(self.state_file) or {}
        now = time.time()
        if st.get("digest") != digest:
            if st.get("digest") and not st.get("closed"):
                append_jsonl(self.root / "logs" / "flags.jsonl", {"ts": round(now, 3), "flag": f"exp:{st.get('name')}",
                                                                  "from": "running", "to": "replaced",
                                                                  "source": "experiment:agent"})
            st = dict(spec, digest=digest, start=round(now, 3), until=round(now + spec["hours"] * 3600, 3), closed=False)
            write_json(self.state_file, st)
            append_jsonl(self.root / "logs" / "flags.jsonl", {"ts": round(now, 3), "flag": f"exp:{st['name']}",
                                                              "from": None, "to": list(st["arms"]),
                                                              "source": "experiment:agent"})
            self._say(f"start:{digest}", f"experiment {st['name']!r} started: arms {list(st['arms'])}, customers split "
                      f"by name, until {time.strftime('%m/%d %H:%M', time.localtime(st['until']))}")
        if st.get("closed"):
            return None
        if now >= float(st["until"]):
            st["closed"] = round(now, 3)
            write_json(self.state_file, st)
            append_jsonl(self.root / "logs" / "flags.jsonl", {"ts": round(now, 3), "flag": f"exp:{st['name']}",
                                                              "from": list(st["arms"]), "to": "closed",
                                                              "source": "experiment:agent"})
            self._say(f"closed:{digest}", f"experiment {st['name']!r} closed after {st['hours']} h; the digest has its "
                      "numbers by arm. Remove or change experiments.json to run another")
            return None
        return st

    def for_customer(self, customer):
        st = self.current()
        if not st or not customer:
            return None
        a = arm_of(st["name"], st["arms"], customer)
        return {"name": st["name"], "arm": a, "value": st["arms"][a]}


# --- A2A tasks and histories that survive a restart (Z3)

def file_task_store(path, log):
    from a2a.server.tasks import InMemoryTaskStore
    from a2a.types.a2a_pb2 import Task

    class FileTaskStore(InMemoryTaskStore):
        def __init__(self):
            super().__init__()
            self._path, self._plock = Path(path), threading.Lock()
            n = 0
            for owner, tasks in (read_json(self._path, {}) or {}).items():
                for tid, b in (tasks or {}).items():
                    try:
                        t = Task()
                        t.ParseFromString(base64.b64decode(b))
                        self._impl.tasks.setdefault(owner, {})[tid] = t
                        n += 1
                    except Exception:
                        continue
            if n:
                log(f"[a2a] {n} tasks from before the restart are kept (.kit/a2a-tasks.json)")

        def _persist(self):
            with self._plock, self._impl.lock:
                out = {}
                for owner, tasks in self._impl.tasks.items():
                    while len(tasks) > KEEP_TASKS:
                        tasks.pop(next(iter(tasks)))
                    out[owner] = {tid: base64.b64encode(t.SerializeToString()).decode() for tid, t in tasks.items()}
            try:
                write_json(self._path, out)
            except OSError as e:
                log(f"[a2a] tasks not written: {e}")

        async def save(self, task, context):
            await super().save(task, context)
            self._persist()

        async def delete(self, task_id, context):
            await super().delete(task_id, context)
            self._persist()

    return FileTaskStore()


def load_histories(root):
    h = read_json(Path(root) / ".kit" / "a2a-histories.json", {})
    return h if isinstance(h, dict) else {}


def save_histories(root, histories):
    try:
        write_json(Path(root) / ".kit" / "a2a-histories.json", histories)
    except OSError:
        pass

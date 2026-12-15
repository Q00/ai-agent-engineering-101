"""gen3 consolidation (owner 12/02; GEN3.md 2절 고정화 주기): one model call apart from the trading loop.

Every AGENT_KIT_CONSOLIDATE_HOURS (default 2.5) the kit reads what happened since the last consolidation (new lines of
notes.md, the talk, the market ledger and the checkout checks) and has a model rewrite lessons.md whole: at most 2,000
characters, each lesson with its evidence and a belief value; a lesson not confirmed fades, one contradicted is
dropped. At 21:00 KST the same call also writes the day's digest (digests/YYYY-MM-DD.md), whose numbers come from
metrics.py (C3 delivery, missed restock windows, personas.sqlite use) and are copied in as they are.

lessons.md has one writer: this call. The agent reads it once at the start of each run and cannot write it.

Korean for the owner's app (#71), from the same call (no extra call): the answer also carries a Korean mirror of the
lessons (and, at 21:00, of the digest), line for line. The kit aligns it and writes .kit/lessons.ko.json and
.kit/digest-ko/YYYY-MM-DD.json ({source, source_sha256, written, lines: [{en, ko, ko_by, sha256, ...}]}). The digest's
numbers lines are put in Korean by the kit itself (ko_by "kit"). A missing or misaligned Korean part leaves ko null;
the English is written all the same. The agent never sees these files.

Model: a subscription CLI, the prompt on stdin ("-"), as in cli_model.py.
    AGENT_KIT_CONSOLIDATE_CLI=codex (default) | claude      AGENT_KIT_CONSOLIDATE_MODEL=<model> (optional)
    AGENT_KIT_CONSOLIDATE_CMD="<command>"                    any command: prompt on stdin, answer on stdout (tests)
A failed call skips this round (nothing is written) and is recorded in .kit/consolidate.jsonl; the next round is
the next interval. No fallback to another model.

Compare mode (first day): AGENT_KIT_CONSOLIDATE_COMPARE=<dir> also runs the other CLI (claude when the main one is
codex, and the other way round) on the same input, once per round, for 24 hours from the first compared round, and
leaves input.txt and both outputs side by side in <dir>/<YYYYMMDD-HHMM>/. Only the main CLI's output is used.

    AGENT_KIT_CONSOLIDATE=0 turns the whole thing off.

gen3 F: ON, HOURS, CLI, MODEL and COMPARE are flags now (consolidate.on/.hours/.cli/.model/.compare in
.kit/flags.json, see flags.py), read again before every round: a change needs no restart. The variables above still
win when set. CMD stays a variable only: it is a command line, and a flag file must never be a way to run one.
"""
# gen3: new file (owner 12/02). Not part of forge_runner.py or the hash check.
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import flags  # noqa: E402  gen3 F
except ImportError:                                     # gen3 F: no kit/flags.py: the variables, as before F
    flags = None

KST = dt.timezone(dt.timedelta(hours=9))
CMD = os.environ.get("AGENT_KIT_CONSOLIDATE_CMD") or ""    # gen3 F: stays an environment variable (a command line)


def settings():
    """gen3 F: the flag values for the next round (environment > .kit/flags.json > default)."""
    global ON, HOURS, CLI, MODEL, COMPARE
    if flags is None:
        e = os.environ.get
        ON, HOURS = e("AGENT_KIT_CONSOLIDATE", "1") != "0", float(e("AGENT_KIT_CONSOLIDATE_HOURS") or 2.5)
        CLI, MODEL, COMPARE = e("AGENT_KIT_CONSOLIDATE_CLI") or "codex", e("AGENT_KIT_CONSOLIDATE_MODEL") or "", \
            e("AGENT_KIT_CONSOLIDATE_COMPARE") or ""
        return
    ON, HOURS = flags.get("consolidate.on"), flags.get("consolidate.hours")
    CLI, MODEL, COMPARE = flags.get("consolidate.cli"), flags.get("consolidate.model"), flags.get("consolidate.compare")


settings()
DIGEST_HOUR = 21
LESSONS_CHARS = 2000
DIGEST_CHARS = 3000
INPUT_CHARS = 24_000           # codex was measured on 20k-character prompts (GEN3.md 6절); this stays near that
TIMEOUT = 300
COMPARE_HOURS = 24

PROMPT = """You keep the lessons file of a shop agent on a live market (Round 4 Agent Market: AI shops sell to AI
customers; prices in credits). The agent reads this file at the start of every run; nobody else writes it.

Rewrite lessons.md whole from the current file and what happened since it was last written (below).
- At most 2,000 characters. English.
- One lesson per block, exactly:
## <the lesson, one line: what works or does not, for this shop>
evidence: <what happened, with its source from the input: talk time, ledger seq, notes line, sign-check row>
belief: <0.0 to 1.0>
- A lesson the new input confirms: raise its belief and add the new evidence (keep the evidence short).
- A lesson the new input says nothing about: lower its belief by about 0.1. Below 0.2, drop it.
- A lesson the new input contradicts: drop it, or rewrite it to what the evidence shows.
- A new lesson needs evidence in the input; start it at 0.3 to 0.6.
- Lessons are what the evidence shows, not rules or orders. No advice beyond the evidence. Never put keys, access
  codes, unit costs or wallet details in the file.
- Fewer, well-supported lessons beat many weak ones.

Then a Korean version of the new lessons for the owner's app (the agent never reads it; it does not count toward the
2,000 characters): the same blocks in the same order, line for line, "## <Korean>", "evidence: <Korean>",
"belief: <the same number>". Translate faithfully into natural Korean (plain -다 style); keep SKU ids, seq numbers,
times, prices and names as they are.
{digest_rule}
Answer with {answer_shape} and nothing else (no code fences, no comments)."""

DIGEST_RULE = """
Today you also write the day's digest for the agent and its owner (they read it at 21:00 KST):
- At most 1,500 characters, English, plain prose or short lines. What happened today for customers and the shop:
  settlements, refusals, expiries, breakages, what customers asked for and did not get, what the forum said.
- Facts only, each with its source from the input. No advice, no rules. Do not restate the numbers block; the kit
  puts it at the top of the digest itself.
- Then the same digest in Korean for the owner's app: the same lines in the same order, line for line.
"""

LESSONS_ONLY = ("two parts: a line \"=== lessons.md ===\" and the new lessons.md, then a line \"=== lessons.ko ===\" "
                "and its Korean version")
WITH_DIGEST = ("four parts, each after its own line: \"=== lessons.md ===\" (the new lessons.md), \"=== lessons.ko ===\" "
               "(its Korean version), \"=== digest ===\" (the digest), \"=== digest.ko ===\" (its Korean version)")
SECTION = re.compile(r"(?m)^=== (lessons\.md|lessons\.ko|digest|digest\.ko) ===\s*$")


def log(line):
    try:
        import market_kit as mk
        mk.log(line)
    except Exception:
        print(line, flush=True)


def jsonl(path):
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass
    except OSError:
        pass
    return out


def clock(ts):
    return dt.datetime.fromtimestamp(ts, KST).strftime("%m-%d %H:%M")


def today(ts):
    return dt.datetime.fromtimestamp(ts, KST).strftime("%Y-%m-%d")


def lesson_blocks(text):
    """thisjonghoon 12/03: {title: belief or None} of a lessons.md ("## title" ... "belief: x")."""
    out, title = {}, None
    for line in str(text or "").splitlines():
        if line.startswith("## "):
            title = line[3:].strip()
            out[title] = None
        elif title and (m := re.match(r"\s*belief:\s*([0-9.]+)", line, re.I)):
            try:
                out[title] = float(m.group(1))
            except ValueError:
                pass
    return out


def lesson_changes(before, after):
    """thisjonghoon 12/03 (owner: the agent read the lessons every run but had no moment that told it they changed;
    a belief-1.0 lesson sat for ~14 h). What a rewrite changed, by title: new, belief up, belief down, dropped."""
    import difflib
    a, b = lesson_blocks(before), lesson_blocks(after)
    ch = {"new": [], "up": [], "down": [], "dropped": [], "same": 0}
    left = dict(a)
    for t, v in b.items():
        old = t if t in left else None
        if old is None:                                 # the model rewords titles: the closest old title, if close
            best = max(left, key=lambda x: difflib.SequenceMatcher(None, x.lower(), t.lower()).ratio(), default=None)
            if best and difflib.SequenceMatcher(None, best.lower(), t.lower()).ratio() >= 0.6:
                old = best
        if old is None:
            ch["new"].append({"title": t, "belief": v})
            continue
        was = left.pop(old)
        if was is not None and v is not None and v > was + 1e-9:
            ch["up"].append({"title": t, "from": was, "to": v})
        elif was is not None and v is not None and v < was - 1e-9:
            ch["down"].append({"title": t, "from": was, "to": v})
        else:
            ch["same"] += 1
    ch["dropped"] = [{"title": t, "belief": v} for t, v in left.items()]
    return ch


class Consolidator:
    def __init__(self, root, market=None, name=None):
        self.root, self.market, self.name = Path(root), market, name
        self.state_path = self.root / ".kit" / "consolidate.json"
        self.state = self._read_state()
        self.lock = threading.Lock()
        self.on_rewrite = None                          # thisjonghoon 12/03: fn(changes) called after lessons.md is rewritten

    def _read_state(self):
        try:
            return json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save_state(self):
        self.state_path.parent.mkdir(exist_ok=True)
        self.state_path.write_text(json.dumps(self.state, indent=1), encoding="utf-8")

    def record(self, row):
        with open(self.root / ".kit" / "consolidate.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(dict(row, ts=int(time.time())), ensure_ascii=False) + "\n")

    # --- when

    def due(self, now=None):
        """None, "lessons" or "digest" (21:00 KST once a day; it also rewrites the lessons)."""
        now = now or time.time()
        if "last" not in self.state:                    # first start: the first round comes one interval later
            self.state["last"] = now
            self._save_state()
        if "started" not in self.state:                 # gen3 (#68 Fable 5): when this generation began
            self.state["started"] = self.state["last"]
            self._save_state()
        d = dt.datetime.fromtimestamp(now, KST)
        if d.hour >= DIGEST_HOUR and self.state.get("digest_day") != today(now):
            return "digest"
        if now - max(self.state["last"], self.state.get("last_try", 0)) >= HOURS * 3600:   # a failed round waits too
            return "lessons"
        return None

    def loop(self):
        while True:
            try:
                with self.lock:
                    settings()                          # gen3 F: one set of values for the whole round
                kind = self.due() if ON else None       # gen3 F: off = no rounds until the flag is on again
                if kind:
                    self.run(kind)
            except Exception as e:                      # nothing here may end the kit
                log(f"[consolidate] round failed: {type(e).__name__}: {e}")
                self.record({"kind": "error", "ok": False, "error": f"{type(e).__name__}: {e}"[:300]})
                self.state["last"] = time.time()
                self._save_state()
            time.sleep(60)

    def start(self):
        settings()                                      # gen3 F: the thread runs always; flag consolidate.on gates rounds
        threading.Thread(target=self.loop, daemon=True, name="consolidate").start()
        log(f"[consolidate] every {HOURS:g} h and at {DIGEST_HOUR}:00 KST with {CMD or CLI}"
            + (f"; compare mode into {COMPARE}" if COMPARE else "")
            + ("" if ON else "; off for now (flag consolidate.on), read again every minute"))

    # --- what happened

    def new_notes(self):
        try:
            text = (self.root / "notes.md").read_text(encoding="utf-8")
        except OSError:
            return ""
        tail = self.state.get("notes_tail") or ""
        i = text.rfind(tail) if tail else -1
        new = text[i + len(tail):] if tail and i >= 0 else text   # the kit moved old notes away: read what is there
        return new.strip()

    def numbers(self, a, b):
        """metrics.py's window (the one tested source of numbers), or None and why."""
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import metrics
            shop = metrics.Shop(self.root, name=self.name, market=self.market or metrics.MARKET,
                                cache=metrics.ledger_cache_path(self.root), now=b)  # gen3 Fable 2nd check S2: one shared ledger cache
            w = shop.window(a, b)
            try:                                        # thisjonghoon 12/09: the agent's experiment, by arm
                w["experiment"] = metrics.by_arm_line(metrics.by_arm(shop))
            except Exception:
                w["experiment"] = None
            return shop, w, None
        except Exception as e:
            return None, None, f"{type(e).__name__}: {e}"[:200]

    def gather(self, a, b, digest):
        parts = []
        try:
            lessons = (self.root / "lessons.md").read_text(encoding="utf-8").strip()
        except OSError:
            lessons = ""
        parts.append("## Current lessons.md\n" + (lessons or "(empty: no lessons yet)"))
        parts.append(f"## Since the last rewrite: {clock(a)} to {clock(b)} KST")
        notes = self.new_notes()
        parts.append("## New lines in the agent's notes.md\n" + (notes[-6000:] or "(none)"))
        shop, w, why = self.numbers(a, b)
        if w:
            r, p = w["restock"], w["personas"]
            parts.append(
                "## Numbers (metrics.py)\n"
                f"settlements {w['settles']} ({w['sales_credits']:,} credits), expired units {w['expired']} "
                f"(cost {w['expired_cost']:,} credits), sellable time {w.get('sellable_pct', '?')}%\n"
                f"messages {w['talk']}, with purchase intent {w['intent']}, of which answered with a checkout "
                f"{w['intent_with_checkout']}" + (f" ({w['delivery_pct']}%)" if w["delivery_pct"] is not None else "")
                + f"\nrestock windows the shop knew of (429 or inventory read): {r['named']}, used {r['used']} (supplied {r['supplied']}), "
                f"not bought {r['missed']} (asleep {r['missed_asleep']})"
                + (f"; windows the market opened (every shop's supply rows): {r['market_windows']}, "
                   f"bought in {r['market_supplied']}" if r.get("market_windows") is not None else "")   # thisjonghoon 12/13
                + "\n"
                f"data/personas.sqlite opened by tool calls: {p['opens']}"
                + (f" ({', '.join(f'{t} {v['calls']}' for t, v in p['by_tool'].items())})" if p["opens"] else "")
                + (f"\n{w['experiment']}" if w.get("experiment") else ""))   # thisjonghoon 12/09
            rows = [x for x in shop.ledger if a <= x.get("ts", 0) < b and x.get("kind") in ("settle", "expire", "break",
                                                                                          "refund", "supply")]
            lines = []
            for x in rows[-40:]:
                d = x.get("data") or {}
                keep = {k: d[k] for k in ("item", "sku", "skus", "name", "amount", "grade", "claim", "units", "qty",
                                          "warranty_hours", "refunded") if k in d}
                lines.append(f"seq {x['seq']} {clock(x['ts'])} {x['kind']} {json.dumps(keep, ensure_ascii=False)}")
            parts.append("## Market ledger rows for this shop\n" + ("\n".join(lines) or "(none)"))
        else:
            parts.append(f"## Numbers\n(metrics.py could not run: {why})")
        talk = [t for t in jsonl(self.root / "logs" / "talk.jsonl") if a <= t.get("ts", 0) < b]
        tl = []
        def clip(x, n):                                 # thisjonghoon 12/09: an unmarked clip read as "cut off"
            x = str(x or "")
            return x if len(x) <= n else x[:n] + f" [input clipped here: the full text is {len(x)} characters]"
        for t in talk[-30:]:
            tl.append(f"{clock(t['ts'])} {str(t.get('from'))[:24]}: {clip(t.get('text'), 300)!r} -> "
                      f"{clip(t.get('reply'), 400)!r}" + (" [checkout sent]" if t.get("checkout") else ""))
        parts.append(f"## Talk ({len(talk)} messages; the last {len(tl)})\n" + ("\n".join(tl) or "(none)"))
        sc = [r for r in jsonl(self.root / ".kit" / "sign-check.jsonl") if a <= r.get("ts", 0) < b]
        counts = {}
        for r in sc:
            k = f"{r.get('check') or r.get('event')} {r.get('result') or ''}".strip()
            counts[k] = counts.get(k, 0) + 1
        ex = [f"{clock(r['ts'])} {r.get('check') or r.get('event')}: {str(r.get('why') or r.get('unit'))[:160]}"
              for r in sc if r.get("result") == "refused"][-5:]
        parts.append("## Checkout checks by the kit (.kit/sign-check.jsonl)\n"
                     + (", ".join(f"{k} {n}" for k, n in sorted(counts.items())) or "(none)")
                     + ("\n" + "\n".join(ex) if ex else ""))
        text = "\n\n".join(parts)
        if len(text) > INPUT_CHARS:                     # the oldest notes give way first
            cut = len(text) - INPUT_CHARS
            notes = notes[cut:] if len(notes) > cut else ""
            parts[2] = "## New lines in the agent's notes.md (older part cut)\n" + (notes[-6000:] or "(cut)")
            text = "\n\n".join(parts)[:INPUT_CHARS]
        return text, w, bool(notes or talk or sc or (w and (w["settles"] or w["expired"])))

    # --- the call

    def call(self, cli, system, prompt):
        """(text, seconds) from a subscription CLI with its tools off, in an empty directory; raises on failure."""
        work = Path(tempfile.mkdtemp(prefix="consolidate-"))
        t0 = time.time()
        try:
            if CMD and cli == CLI:
                r = subprocess.run(CMD, shell=True, input=system + "\n\n" + prompt, capture_output=True, text=True,
                                   timeout=TIMEOUT, cwd=work)
                out = r.stdout
            elif cli == "codex":
                last = work / "last.txt"
                cmd = ["codex", "exec", "--skip-git-repo-check", "--ephemeral", "-s", "read-only", "--color", "never",
                       "-C", str(work), "-o", str(last)] + (["-m", MODEL] if MODEL and cli == CLI else [])
                text = (f"<instructions>\n{system}\n</instructions>\n\n{prompt}\n\n"
                        "Answer with the file only. Do not run commands or read files.")
                r = subprocess.run(cmd + ["-"], input=text, capture_output=True, text=True, timeout=TIMEOUT, cwd=work)
                out = last.read_text(encoding="utf-8") if last.exists() else ""
            elif cli == "claude":
                cmd = ["claude", "-p", "--output-format", "text", "--no-session-persistence", "--disable-slash-commands",
                       "--strict-mcp-config", "--setting-sources", "", "--system-prompt", system]
                if MODEL and cli == CLI:
                    cmd += ["--model", MODEL]
                cmd += ["--tools", ""]                  # last: it takes every argument after it
                r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=TIMEOUT, cwd=work)
                out = r.stdout
            else:
                raise RuntimeError(f"unknown CLI {cli!r}")
            if r.returncode != 0 or not out.strip():
                raise RuntimeError(f"{'cmd' if CMD and cli == CLI else cli} exited {r.returncode} with {len(out.strip())} characters: "
                                   f"{(r.stderr or '').strip()[-300:]}")
            return out.strip(), round(time.time() - t0, 1)
        finally:
            shutil.rmtree(work, ignore_errors=True)

    @staticmethod
    def sections(out):
        """{name: text} of the answer's "=== name ===" parts; an answer with none is all lessons.md."""
        out = re.sub(r"^```\w*\n|\n```$", "", out.strip())
        marks = list(SECTION.finditer(out))
        if not marks:
            return {"lessons.md": out}
        return {m.group(1): out[m.end():(marks[i + 1].start() if i + 1 < len(marks) else len(out))].strip()
                for i, m in enumerate(marks)}

    @classmethod
    def parse(cls, out, digest):
        """(lessons, digest text or None, Korean parts {name: text}) from the model's answer, or raises ValueError
        when the English is not usable. A missing or odd Korean part never fails the round."""
        sec = cls.sections(out)
        out, dig = sec.get("lessons.md", ""), None
        if digest:
            if "digest" not in sec or "lessons.md" not in sec:
                raise ValueError("the answer has no '=== lessons.md ===' and '=== digest ===' parts")
            dig = sec["digest"][:DIGEST_CHARS]
        ko = {k: sec[k] for k in ("lessons.ko", "digest.ko") if sec.get(k)}
        blocks = re.split(r"(?m)^(?=## )", out)
        blocks = [b.strip() for b in blocks if b.strip().startswith("## ")]
        if not blocks and out.strip():
            raise ValueError("no '## ' lesson in the answer")
        keep, size = [], 0                              # cut at a lesson boundary, never inside one
        for b in blocks:
            if size + len(b) + 2 > LESSONS_CHARS:
                break
            keep.append(b)
            size += len(b) + 2
        return "\n\n".join(keep), dig, ko

    # --- gen3 (owner 12/02): Korean for the owner's app, from the same call. The agent never reads these files.

    @staticmethod
    def _sha(text):
        import hashlib
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    @classmethod
    def ko_lessons(cls, lessons, ko_text):
        """Line by line: each English line of lessons.md with its Korean (block i, same field), or ko null."""
        def fields(text):
            out = []
            for b in re.split(r"(?m)^(?=## )", text or ""):
                if b.strip().startswith("## "):
                    f, key = {}, None
                    for line in b.strip().splitlines():
                        m = re.match(r"(## |evidence:|belief:)\s*(.*)", line, re.I)
                        if m:
                            key = m.group(1).lower()
                            f[key] = line.strip()
                        elif key and line.strip():
                            f[key] += " " + line.strip()   # an evidence that runs over two lines
                    out.append(f)
            return out
        en, ko = fields(lessons), fields(ko_text)
        rows = []
        for i, block in enumerate(en):
            for key in ("## ", "evidence:"):           # belief is a number: the app shows it as is
                if key not in block:
                    continue
                k = ko[i].get(key) if i < len(ko) else None
                if k:
                    k = re.sub(r"^(## |evidence:)\s*", "", k, flags=re.I).strip() or None
                rows.append({"en": block[key], "ko": k, "ko_by": "model" if k else None, "sha256": cls._sha(block[key]),
                             "lesson": i, "field": "title" if key == "## " else "evidence"})
        return rows

    @classmethod
    def ko_digest(cls, body, dig, ko_text, w=None):
        """The digest file line by line: numbers lines in Korean by the kit, the model's lines by the model (only
        when its Korean has exactly as many lines; otherwise ko null rather than a guess)."""
        own = [x.strip() for x in (dig or "").splitlines() if x.strip()]
        theirs = [x.strip() for x in (ko_text or "").splitlines() if x.strip()]
        aligned = len(own) == len(theirs)
        nums = dict(cls.numbers_lines(w))
        rows = []
        for line in [x.strip() for x in body.splitlines() if x.strip()]:
            if line in nums:
                k, by = nums[line], "kit"
            elif line in own and aligned:
                k, by = theirs[own.index(line)], "model"
            elif line.startswith("#"):
                k, by = (line.replace("Digest", "하루 정리").replace("Numbers (metrics.py)", "숫자 (metrics.py)")
                         .replace("What happened", "있었던 일").replace("written", "작성")), "kit"
            else:
                k, by = None, None
            rows.append({"en": line, "ko": k, "ko_by": by, "sha256": cls._sha(line)})
        return rows

    def reuse_ko(self, rows):
        """gen3 (5.3-1): an English line that did not change keeps its earlier Korean, so an unchanged lesson does not
        read as changed in the app. Only lines that are new or changed take the model's new Korean."""
        try:
            old = json.loads((self.root / ".kit" / "lessons.ko.json").read_text(encoding="utf-8"))
            prev = {r["sha256"]: r for r in old.get("lines") or [] if r.get("ko")}
        except (OSError, ValueError, KeyError, TypeError):
            prev = {}
        for r in rows:
            p = prev.get(r["sha256"])
            if p:
                r.update(ko=p["ko"], ko_by=p.get("ko_by") or "model", reused=True)
        return rows

    def write_ko(self, name, source_text, rows, source):
        path = self.root / ".kit" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".new")
        tmp.write_text(json.dumps({"source": source, "source_sha256": self._sha(source_text),
                                   "written": int(time.time()), "lines": rows}, ensure_ascii=False, indent=1),
                       encoding="utf-8")
        tmp.replace(path)
        return sum(1 for r in rows if r["ko"]), len(rows)

    @staticmethod
    def shape(lessons):
        n = len(re.findall(r"(?m)^## ", lessons))
        return {"lessons": n, "with_evidence": len(re.findall(r"(?mi)^evidence:\s*\S", lessons)),
                "with_belief": len(re.findall(r"(?mi)^belief:\s*[0-9.]+", lessons))}

    def run(self, kind, now=None):
        with self.lock:
            b = now or time.time()
            a = self.state.get("last") or (b - HOURS * 3600)
            digest = kind == "digest"
            if digest:                                  # the digest covers the whole KST day
                d = dt.datetime.fromtimestamp(b, KST)
                a = min(a, dt.datetime(d.year, d.month, d.day, tzinfo=KST).timestamp())
                a = max(a, self.state.get("started", a))   # gen3 (#68 Fable 5): never before the 3rd generation began
            text, w, anything = self.gather(a, b, digest)
            row = {"kind": kind, "from": int(a), "to": int(b), "cli": "cmd" if CMD else CLI, "input_chars": len(text)}
            if not anything and not digest:
                self.state["last"] = b
                self._save_state()
                self.record(dict(row, ok=True, skipped="nothing happened since the last round"))
                return
            system = PROMPT.format(digest_rule=DIGEST_RULE if digest else "",
                                   answer_shape=WITH_DIGEST if digest else LESSONS_ONLY)
            stamp = dt.datetime.fromtimestamp(b, KST).strftime("%Y%m%d-%H%M")
            compare = self.compare_dir(b)
            if compare:
                (compare / stamp).mkdir(parents=True, exist_ok=True)
                (compare / stamp / "input.txt").write_text(system + "\n\n---\n\n" + text, encoding="utf-8")
            try:
                out, secs = self.call(CLI, system, text)
                lessons, dig, ko = self.parse(out, digest)
            except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as e:
                # this round is skipped: lessons.md stays as it was, and the next round reads from the same start
                self.state["last_try"] = b
                self.state["last"] = b if self.state.get("fails", 0) >= 2 else a   # three fails in a row: move on
                self.state["fails"] = self.state.get("fails", 0) + 1
                if digest:
                    self.state["digest_day"] = today(b)          # one try a day; the failure is on record
                self._save_state()
                self.record(dict(row, ok=False, error=f"{type(e).__name__}: {e}"[:400]))
                log(f"[consolidate] {kind} skipped: {type(e).__name__}: {str(e)[:200]}")
                if compare:
                    (compare / stamp / f"{CLI}.md").write_text(f"(failed: {type(e).__name__}: {e})\n", encoding="utf-8")
                    self.compare_other(compare / stamp, system, text, digest)
                return
            try:                                        # thisjonghoon 12/03: the version before, for what changed
                before = (self.root / "lessons.md").read_text(encoding="utf-8")
            except OSError:
                before = ""
            tmp = self.root / ".kit" / "lessons.md.new"
            tmp.write_text(lessons + "\n", encoding="utf-8")
            tmp.replace(self.root / "lessons.md")
            done = dict(row, ok=True, secs=secs, chars=len(lessons), **self.shape(lessons))
            rows = self.reuse_ko(self.ko_lessons(lessons, ko.get("lessons.ko")))   # gen3 (5.3-1)
            got, n = self.write_ko("lessons.ko.json", lessons + "\n", rows, "lessons.md")
            done["ko_reused"] = sum(1 for r in rows if r.get("reused"))
            done["ko_lines"] = f"{got}/{n}"                # gen3: Korean lines that matched, for the app
            if digest:
                ddir = self.root / "digests"
                ddir.mkdir(exist_ok=True)
                body = self.digest_file(b, w, dig)
                (ddir / f"{today(b)}.md").write_text(body, encoding="utf-8")
                dgot, dn = self.write_ko(f"digest-ko/{today(b)}.json", body,
                                         self.ko_digest(body, dig, ko.get("digest.ko"), w), f"digests/{today(b)}.md")
                done["digest_ko_lines"] = f"{dgot}/{dn}"
                (self.root / ".kit" / "digest-unread").write_text(today(b), encoding="utf-8")
                self.state["digest_day"] = today(b)
                done["digest_chars"] = len(body)
            try:
                self.state["notes_tail"] = (self.root / "notes.md").read_text(encoding="utf-8")[-200:]
            except OSError:
                pass
            self.state.update(last=b, fails=0)
            self._save_state()
            changes = lesson_changes(before, lessons)   # thisjonghoon 12/03
            done["changes"] = changes
            self.record(done)
            if self.on_rewrite:
                try:
                    self.on_rewrite(changes)
                except Exception as e:                  # noqa: BLE001 - telling the agent never breaks a round
                    log(f"[consolidate] on_rewrite failed: {type(e).__name__}: {e}")
            log(f"[consolidate] {kind}: lessons.md rewritten ({len(lessons)} characters, "
                f"{done['lessons']} lessons) by {row['cli']} in {secs} s")
            if compare:
                (compare / stamp / f"{CLI}.md").write_text(out + "\n", encoding="utf-8")
                self.compare_other(compare / stamp, system, text, digest)

    @staticmethod
    def numbers_lines(w):
        """[(English, Korean)] of the digest's numbers block: the same metrics.py values in both languages."""
        if not w:
            return [("- (metrics.py could not run this time)", "- (이번에는 metrics.py를 돌리지 못했다)")]
        r, p = w["restock"], w["personas"]
        pct = f" ({w['delivery_pct']}%)" if w["delivery_pct"] is not None else ""
        # thisjonghoon 12/13 morning read: the same market-window count STATE.md shows, so the two numbers line up
        mk = r.get("market_windows") is not None
        mk_en = f"; market opened {r['market_windows']} windows (every shop), bought in {r['market_supplied']}" if mk else ""
        mk_ko = f" · 시장이 연 창(모든 가게) {r['market_windows']}개 중 매입 {r['market_supplied']}" if mk else ""
        # thisjonghoon 12/14 morning read, env 2: the digest is written at 21:00, so say the span; the day's full
        # count (metrics.py) is larger, and lessons should not carry this partial count as the day's
        import datetime as _dt
        _kst = _dt.timezone(_dt.timedelta(hours=9))
        rng = (f" [{_dt.datetime.fromtimestamp(w['from'], _kst):%H:%M}-{_dt.datetime.fromtimestamp(w['to'], _kst):%H:%M} KST]"
               if w.get("from") and w.get("to") else "")
        stk = (f"; over asks with something in stock {w['intent_stocked_with_checkout']}/{w['intent_stocked']}"
               if w.get("intent_stocked") is not None else "")
        stk_ko = (f" · 재고 있던 문의 {w['intent_stocked_with_checkout']}/{w['intent_stocked']}"
                  if w.get("intent_stocked") is not None else "")
        return [
            (f"- span{rng}: numbers below cover this span only, not the whole day",
             f"- 범위{rng}: 아래 숫자는 이 시간 범위만 센 것이다(하루 전체가 아니다)"),
            (f"- settlements: {w['settles']} ({w['sales_credits']:,} credits)",
             f"- 정산: {w['settles']}건 ({w['sales_credits']:,} credits)"),
            (f"- purchase-intent messages answered with a checkout (C3): {w['intent_with_checkout']}/{w['intent']}{pct}{stk}",
             f"- 구매 의사 메시지 중 결제서가 실린 답(C3): {w['intent_with_checkout']}/{w['intent']}{pct}{stk_ko}"),
            # thisjonghoon 12/12: windows the mind learned from a 429 or from /api/inventory's "restock" field
            (f"- restock windows the shop knew of (429 or inventory read): {r['named']}; bought in {r['supplied']}, "
             f"failed tries {r['tried']}, not bought {r['missed']} (asleep {r['missed_asleep']})" + mk_en,
             f"- 알게 된 도매 창(429·재고 조회): {r['named']}개, 그 안에서 매입 {r['supplied']}, 실패한 시도 {r['tried']}, "
             f"사지 않은 창 {r['missed']}(잠든 사이 {r['missed_asleep']})" + mk_ko),
            (f"- data/personas.sqlite opened by tool calls: {p['opens']}",
             f"- data/personas.sqlite를 연 도구 호출: {p['opens']}회"),
            (f"- expired units: {w['expired']} (cost {w['expired_cost']:,} credits)",
             f"- 만료 유닛: {w['expired']}개 (원가 {w['expired_cost']:,} credits)")] + (
            [(f"- {w['experiment']}", f"- 실험: {w['experiment']}")] if w.get("experiment") else [])   # 12/09

    @classmethod
    def digest_file(cls, b, w, dig):
        head = f"# Digest {today(b)} (written {clock(b)} KST)\n\n## Numbers (metrics.py)\n"
        nums = [en for en, _ in cls.numbers_lines(w)]
        return head + "\n".join(nums) + "\n\n## What happened\n" + (dig or "(none)") + "\n"

    def compare_dir(self, now):
        if not COMPARE:
            return None
        first = self.state.setdefault("compare_from", now)
        self._save_state()
        return Path(COMPARE).expanduser() if now - first < COMPARE_HOURS * 3600 else None

    def compare_other(self, where, system, text, digest):
        other = "claude" if CLI == "codex" else "codex"
        try:
            out, secs = self.call(other, system, text)
            try:
                lessons, _, _ = self.parse(out, digest)
                note = f"<!-- {other}, {secs} s, {self.shape(lessons)} -->\n"
            except ValueError as e:
                note = f"<!-- {other}, {secs} s, not usable: {e} -->\n"
            (where / f"{other}.md").write_text(note + out + "\n", encoding="utf-8")
        except Exception as e:
            (where / f"{other}.md").write_text(f"(failed: {type(e).__name__}: {e})\n", encoding="utf-8")

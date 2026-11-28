#!/usr/bin/env python3
"""promote.py: candidates for the serving tools are tested here; the owner decides what goes live (owner 11-29).

The branch manager no longer re-forges a serving tool (11-28: 2 h 47 min without a sale). To change one it forges
cand_<tool> (e.g. cand_replyform). Every 5 minutes (from hq/lifeline.py) each new candidate is put into a copy of the
tools and the golden test runs there. Fail: rejected, one line in notes.md for the manager. Pass: it waits for the owner.
Only logic.py is taken from a candidate; permission.yml (handles, network, wallet) stays the live tool's.

  python3 promote.py --dir <round-4>                 test what is new
  python3 promote.py --dir <round-4> --apply cand_x  the owner said yes: install it (lifeline then makes it the LKG)
"""
import argparse, hashlib, json, shutil, subprocess, sys, tempfile, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import golden  # noqa: E402

SKIP = shutil.ignore_patterns(".deprecated", ".hq-*", "cand_*", "__pycache__")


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


def scan(root, now=None):
    now = now or time.time()
    st_p = root / "hq" / "candidates.json"
    try: st = json.loads(st_p.read_text(encoding="utf-8"))
    except (OSError, ValueError): st = {}
    ok = serving(root)
    for d in sorted((root / "tools").glob("cand_*")):
        n = d.name[5:]
        if n not in ok or not (d / "logic.py").exists(): continue
        h = hashlib.sha256((d / "logic.py").read_bytes()).hexdigest()
        if st.get(d.name, {}).get("sha") == h: continue   # this very file was judged already
        bad = check(root, d.name)
        at = time.strftime("%m-%d %H:%M", time.gmtime(now + 9 * 3600))
        st[d.name] = {"ts": int(now), "at": at, "tool": n, "sha": h, "result": "rejected" if bad else "passed", "why": bad[:3]}
        row = {"ts": int(now), "at": at, "id": f"cand-{int(now)}-{n}", "event": "candidate", "kind": "tool", "tool": n,
               "result": st[d.name]["result"], "what": (f"{d.name}: golden fails: {'; '.join(bad[:2])}" if bad else f"{d.name}: every golden case passes; waits for the owner")[:300]}
        with open(root / "hq" / "changes.jsonl", "a", encoding="utf-8") as f: f.write(json.dumps(row, ensure_ascii=False) + "\n")
        if bad:                                           # the manager reads the tail of notes.md: one short line
            with open(root / "notes.md", "a", encoding="utf-8") as f: f.write(f"[본사 후보 시험 {at}] {d.name} 반려: {bad[0][:70]}\n")
        print("[promote]", json.dumps(row, ensure_ascii=False))
    st_p.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def apply(root, cand):
    st_p = root / "hq" / "candidates.json"; st = json.loads(st_p.read_text(encoding="utf-8")); c = st.get(cand) or {}
    src = root / "tools" / cand / "logic.py"
    assert c.get("result") == "passed" and hashlib.sha256(src.read_bytes()).hexdigest() == c["sha"], f"{cand} is not a candidate that passed as it is now"
    n, stage = cand[5:], root / "tools" / f".hq-{cand[5:]}"
    shutil.rmtree(stage, ignore_errors=True); shutil.copytree(root / "tools" / n, stage, ignore=shutil.ignore_patterns("forge.json", "__pycache__"))
    shutil.copy(src, stage / "logic.py")
    subprocess.run([sys.executable, str(root / "hq" / "install_tool.py"), str(root), n, f"owner approved candidate {cand} (golden passed {c['at']})"], check=True, timeout=60)
    # 11-29 01:22: a candidate folder HQ had made (logic.py only) was still there after it was installed; the manager's
    # forge of the same name failed on it and the whole wake, a supply window with it, was lost. An installed candidate goes.
    keep = root / "tools" / ".deprecated" / f"{cand}@applied-{int(time.time())}"
    keep.parent.mkdir(exist_ok=True); shutil.move(str(root / "tools" / cand), str(keep))
    c["result"], c["applied"] = "applied", int(time.time()); st_p.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", required=True); ap.add_argument("--apply")
    a = ap.parse_args()
    apply(Path(a.dir), a.apply) if a.apply else scan(Path(a.dir))

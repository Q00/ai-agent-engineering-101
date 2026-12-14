#!/usr/bin/env python3
"""The owner's diagnose button, run as root (12-03, owner 'New 5-minute root cron').

The dashboard feed runs as the market user, which cannot run codex under /root (PermissionError at 07:15). The feed now only
writes hq/consult_request.json {by, at}; this runner, from root's crontab every 5 minutes, takes the file away first (so a
press is run once) and starts consult.py --owner, its output in hq/consult_button.log as before. No file: nothing happens.

    python3 hq/consult_runner.py --dir <round-4>          (root cron, every 5 minutes)
    python3 hq/consult_runner.py --selftest
"""
import argparse, json, os, subprocess, sys, tempfile, time
from pathlib import Path


def take(root):
    """The pending request, removed so the next run does not repeat it; None when there is none or it is not the owner's."""
    p = Path(root) / "hq" / "consult_request.json"
    t = p.with_name(f"consult_request.taken-{os.getpid()}.json")
    try: p.rename(t)
    except FileNotFoundError: return None
    try: req = json.loads(t.read_text(encoding="utf-8"))
    except (OSError, ValueError): req = {}
    finally: t.unlink(missing_ok=True)
    return req if req.get("by") == "owner" else None


def run(root, cmd=None):
    req = take(root)
    if not req: return None
    cmd = cmd or [sys.executable, str(Path(root) / "hq" / "consult.py"), "--dir", str(root), "--reason", "사장님 버튼 by=owner", "--owner"]
    with open(Path(root) / "hq" / "consult_button.log", "a") as log:
        log.write(f"[runner] {time.strftime('%m-%d %H:%M:%S', time.gmtime(time.time() + 9 * 3600))} KST: owner request at {req.get('at')}\n"); log.flush()
        return subprocess.call(cmd, stdout=log, stderr=subprocess.STDOUT, timeout=900)


def selftest():
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "hq").mkdir()
        assert run(d, ["true"]) is None                                     # no request: nothing runs
        (Path(d) / "hq" / "consult_request.json").write_text(json.dumps({"by": "owner", "at": 1}))
        assert run(d, ["true"]) == 0 and not (Path(d) / "hq" / "consult_request.json").exists()   # runs once, file gone
        assert run(d, ["true"]) is None                                     # the next run does not repeat it
        (Path(d) / "hq" / "consult_request.json").write_text(json.dumps({"by": "auto", "at": 1}))
        assert run(d, ["true"]) is None                                     # only the owner's press
        assert "[runner]" in (Path(d) / "hq" / "consult_button.log").read_text()
    print("selftest ok")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--dir"); ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest: selftest()
    else: print(run(a.dir))

"""Operator handoff for the exact reviewed v3; Shop and broker retain all gates."""
import argparse
import ctypes
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time
import urllib.request
from uuid import uuid4

KST = timezone(timedelta(hours=9))
SHA = "1f9e01f86bd92032ed8c5c334185f5a6a49538f06050c8d6c704e751360577c4"
REVIEW = "5b2621b3adff96655510ad893701017d70df51e39075f6d5a7b1c255db7651ff"
KEY = re.compile(rb'("allow_restock"\s*:\s*)(true|false)\b')


def emit(**data):
    print(json.dumps(data, ensure_ascii=True), flush=True)


def kst(ts):
    return datetime.fromtimestamp(ts, KST).isoformat(timespec="seconds")


def doc(path):
    return json.loads(path.read_bytes())


def policy_bytes(raw, before, after):
    hits = list(KEY.finditer(raw))
    if len(hits) != 1 or json.loads(raw).get("allow_restock") is not before:
        raise ValueError("unexpected allow_restock state or duplicate key")
    hit = hits[0]
    changed = raw[:hit.start(2)] + (b"true" if after else b"false") + raw[hit.end(2):]
    if json.loads(changed) != {**json.loads(raw), "allow_restock": after}:
        raise ValueError("policy edit affected other fields")
    return changed


def update_policy(policy, raw, replacement):
    with tempfile.NamedTemporaryFile(dir=policy.parent, prefix=".v3-policy-", delete=False) as f:
        f.write(replacement)
        candidate = Path(f.name)
    try:
        if policy.read_bytes() != raw:
            raise RuntimeError("concurrent policy edit")
        # ReplaceFileW preserves destination permissions and other file attributes.
        replace = ctypes.WinDLL("kernel32", use_last_error=True).ReplaceFileW
        replace.argtypes = [ctypes.c_wchar_p] * 3 + [ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p]
        if not replace(str(policy), str(candidate), None, 0, None, None):
            raise ctypes.WinError(ctypes.get_last_error())
        if policy.read_bytes() != replacement:
            raise RuntimeError("policy write did not verify")
    finally:
        candidate.unlink(missing_ok=True)


def restore(project, run):
    policy = project / "policy.json"
    backup = run / "policy.before"
    if not backup.is_file():
        return
    raw = policy.read_bytes()
    if json.loads(raw).get("allow_restock") is False:
        update_policy(policy, raw, policy_bytes(raw, False, True))
    notes_path = project / "notes.md"
    notes_raw = notes_path.read_bytes()
    old_notes = (run / "notes.before").read_bytes()
    marked = 0
    if notes_raw.startswith(old_notes):
        parts = notes_raw[len(old_notes):].splitlines(keepends=True)
        for i, line in enumerate(parts):
            text = line.decode("utf-8")
            if ("[과거·해제됨 " not in text and re.search(r"allow_restock\s*[:=]\s*false|사입\s*(?:OFF|꺼짐|중단|비활성)", text, re.I)):
                at = datetime.fromtimestamp(policy.stat().st_mtime, KST).strftime("%H:%M")
                parts[i] = f"[과거·해제됨 {at}] ".encode() + line
                marked += 1
        if marked:
            (run / "notes.before-mark").write_bytes(notes_raw)
            update_policy(notes_path, notes_raw, old_notes + b"".join(parts))
    notes = notes_path.read_text(encoding="utf-8-sig").splitlines()
    emit(on=kst(policy.stat().st_mtime), backup_matches=policy.read_bytes() == backup.read_bytes(),
         notes_resume=any("사입 재개" in line for line in notes[:4]),
         off_notes_marked=marked, notes_prefix_unchanged=notes_raw.startswith(old_notes),
         policy_on=doc(policy).get("allow_restock") is True)


def market():
    with urllib.request.urlopen("https://market.ourolabs.ai/api/restock", timeout=5) as stream:
        state = json.load(stream)
    if abs(time.time() - state["now"]) > 15:
        raise ValueError("stale market status")
    return state


def rows(path):
    with path.open("rb") as stream:
        for line in stream:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                yield row


def deploy(project, root, package, run, max_off_seconds=3480):
    sys.path.insert(0, str(root / "runtime"))
    from approved_forge import FILES, canonical, digest, quiet
    from approved_forge_broker import Broker, create, stage_directory
    from approved_forge_worker import checked
    from tool_versions import read_version

    b = Broker.live(lambda: False, lambda _: {})
    raw_review = (package / "review.json").read_bytes()
    review = json.loads(raw_review)
    files = {name: (package / name).read_bytes() for name in FILES}
    policy = project / "policy.json"
    sales = read_version(project / "tools", "sales_handler")
    assert b.enabled() and digest(raw_review) == REVIEW and review["bundle_sha"] == SHA
    assert review["replay_turns"] >= 300 and review["matched_turns"] == review["replay_turns"]
    assert review["real_utterances"] is True and review["wrong_issuances"] == review["actual_paid"] == review["checkout_differences"] == 0
    assert sales.version == review["sales_version"] and digest(sales.as_bytes()["logic.py"]) == review["sales_sha"]
    for name, expected in review["sandbox_dependencies"].items():
        assert read_version(project / "tools", name).bundle_sha == expected

    def prepare(preceding=None):
        rid = uuid4().hex
        while preceding and rid >= preceding:
            rid = uuid4().hex
        meta = dict(schema=1, request_id=rid, tool="supply_batch", version=3,
                    expires_at=int(time.time()) + 3600, base_bundle_sha=review["base_bundle_sha"],
                    sha256={name: digest(data) for name, data in files.items()},
                    review_sha=digest(canonical(review)))
        pack = b._validate_publishable(meta, files)
        assert pack.bundle_sha == SHA and b._base(pack)[0]
        return rid, meta, pack

    def submit(draft):
        rid, meta, pack = draft
        state = market()
        if not quiet(False, 90, {}, state, time.time()) or doc(policy)["allow_restock"] is not False:
            raise RuntimeError("inbox submission is outside the closed/off guard")
        tmp = stage_directory(b.inbox, ".stage-")
        dst = b.inbox / rid
        try:
            for name, data in files.items():
                create(tmp / name, data)
            create(tmp / "approval.json", canonical(meta))
            create(tmp / "review.json", canonical(review))
            tmp.rename(dst)
        finally:
            if tmp.exists():
                shutil.rmtree(tmp)
        assert checked(dst)[2] == pack
        emit(request=rid, bundle_sha=SHA, expires=kst(pack.expires_at))
        return rid

    prepare()
    deadline = time.monotonic() + 330
    while True:
        state = market()
        progress = project / "market_input/supply_batch_progress.jsonl"
        recent_progress = progress.exists() and time.time() - progress.stat().st_mtime < 155
        worker_state = doc(root / "state/restock-status.json")
        now = time.time()
        reservations = doc(root / "shop-state/reservations.json")
        idle = (now - (project / "logs/talk.jsonl").stat().st_mtime >= 90
                and reservations["active"] == 0 and 0 <= now - reservations["sampled_at"] < 10)
        if (quiet(False, 90, {}, state, time.time()) and state["opens_at"] - time.time() >= 25 and not recent_progress
                and quiet(False, 90, {}, worker_state, time.time()) and idle):
            if progress.exists():
                import msvcrt
                with progress.open("rb") as f:
                    try:
                        msvcrt.locking(f.fileno(), msvcrt.LK_NBRLCK, 1)
                    except OSError:
                        pass
                    else:
                        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
                        break
            else:
                raise RuntimeError("purchase journal unavailable; policy unchanged")
        if time.monotonic() >= deadline:
            raise RuntimeError("window or supply activity did not clear; policy unchanged")
        time.sleep(5)

    raw = policy.read_bytes()
    off = policy_bytes(raw, True, False)
    current_sales = read_version(project / "tools", "sales_handler")
    assert current_sales.version == sales.version and current_sales.sha == sales.sha
    pending = prepare()
    with (run / "notes.before").open("xb") as f:
        f.write((project / "notes.md").read_bytes())
    with (run / "policy.before").open("xb") as f:
        f.write(raw)
    try:
        update_policy(policy, raw, off)
        off_at = time.time()
        emit(off=kst(off_at), next_window=kst(state["opens_at"]))
        rid = submit(pending)
        skipped = False
        last_state = None
        while time.time() - off_at < max_off_seconds:
            if doc(policy)["allow_restock"] is not False or not b.enabled():
                emit(stopped="guard_changed")
                return
            result_path = b.results / f"{rid}.json"
            result = doc(result_path) if result_path.is_file() else {}
            active = doc(project / "logs/tool_registry.json")["active"]["supply_batch"]
            offer = (root / "shop-inbox" / f"{rid}.json").is_file()
            status = result.get("status")
            state_key = (rid, (b.approvals / rid).is_dir(), offer, status, active["version"])
            if state_key != last_state:
                emit(state=state_key)
                last_state = state_key
            if status == "published" and active["version"] == 3 and active["bundle_sha"] == SHA:
                hits = [x for x in rows(b.log) if x.get("request_id") == rid and x.get("passed") is True
                        and x.get("bundle_sha") == SHA]
                if len(hits) == 1:
                    emit(published=rid, at=kst(hits[0]["ts"]), loaded_sha=SHA)
                    return
            if status in {"sandbox_rejected", "base_conflict", "invalid_request"}:
                emit(stopped=status, request=rid)
                return
            if offer is False and (b.approvals / rid).is_dir():
                hint = ("Submit the approved tool package now with exactly this JSON move: "
                        + json.dumps({"action": "forge_tool", "args": {"approved_request": rid}}, sort_keys=True)
                        + ". Do not send any source, files, digest, or other tool proposal.")
                fingerprint = hashlib.sha256(hint.encode()).hexdigest()
                matching = [line[:8] for line in (project / "logs/agent-kit.log").read_text(
                    encoding="utf-8", errors="replace").splitlines() if fingerprint in line]
                if matching:
                    stamp = datetime.combine(datetime.now(KST).date(),
                                             datetime.strptime(matching[-1], "%H:%M:%S").time(), KST).timestamp()
                    if stamp > time.time() + 1:
                        stamp -= 86400
                    turn = next((x for x in rows(project / "logs/react.jsonl")
                                 if stamp <= x.get("ts", 0) <= stamp + 2
                                 and x.get("action") in ("sleep", "reply")), None)
                    if turn:
                        def excerpt(value):
                            return re.sub(r"eyJ[\w.-]+|0x[0-9a-fA-F]{20,}|(?i:bearer)\s+\S+",
                                          "[redacted]", str(value or ""))[:500]
                        emit(skipped=rid, at=kst(turn["ts"]), action=turn["action"],
                             thought=excerpt(turn.get("thought")),
                             why=excerpt(turn.get("args", {}).get("why")),
                             observation=excerpt(turn.get("observation")) or None)
                        if skipped:
                            return
                        while time.time() - off_at < max_off_seconds:
                            if quiet(False, 90, {}, market(), time.time()):
                                rid = submit(prepare(rid))
                                skipped = True
                                break
                            time.sleep(3)
            # A rejected publication can leave a result without changing the live registry.
            time.sleep(3)
        emit(stopped="time_limit", request=rid)
    finally:
        restore(project, run)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("package", type=Path)
    parser.add_argument("run", type=Path)
    parser.add_argument("--restore", action="store_true")
    parser.add_argument("--max-off-seconds", type=int, default=3480)
    args = parser.parse_args()
    if not 60 <= args.max_off_seconds <= 3480:
        parser.error("--max-off-seconds must be in 60..3480")
    project = args.root / "project"
    if args.restore:
        restore(project, args.run)
    else:
        deploy(project, args.root / "tool-forge/approved-forge", args.package, args.run, args.max_off_seconds)

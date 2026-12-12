"""Preserve the v5 quote ledger. Rotate closed window attempts only, never confirm payments."""
import hashlib
import json
import os
from pathlib import Path
import time
import uuid

LIMIT = 1024 * 1024
ROTATE_AT = LIMIT * 8 // 10


def inspect_journal(raw, now):
    if len(raw) > LIMIT * 4 or (raw and not raw.endswith(b"\n")):
        raise ValueError("journal boundary")
    active, pays, pending, old = [], set(), set(), 0
    for line in raw.splitlines(keepends=True):
        row = json.loads(line)
        stage = row["stage"]
        if stage in ("start", "pay"):
            window = row["window"]
            if (not isinstance(window, list) or len(window) != 3 or
                    any(type(v) is not int for v in window) or window[1] >= window[2]):
                raise ValueError("window")
            if stage == "start" and window[2] < now - 86400:
                old += 1
                continue
        if stage in ("pay", "confirmed"):
            key = row["quote"]
            if not isinstance(key, str) or not key:
                raise ValueError("bad quote")
            if stage == "pay":
                if key in pays or type(row["wei"]) is not int or row["wei"] <= 0:
                    raise ValueError("payment conflict")
                pays.add(key)
                pending.add(key)
            else:
                if key not in pending:
                    raise ValueError("unpaired confirmation")
                pending.remove(key)
        elif stage != "start":
            raise ValueError("unknown stage")
        active.append(line)
    return dict(size=len(raw), archived_starts=old, pays=len(pays),
                pending=len(pending), sha256=hashlib.sha256(raw).hexdigest()), b"".join(active)


def between_windows(project, now):
    win = json.loads((project / "app/staff-chat/restock.json").read_bytes())
    return (win.get("open") is False and win.get("round") == 4
            and 0 <= now - win["fetched_at"] <= 60 and abs(now-win["now"]) <= 65
            and win["opens_at"] > now + 120)


def durable(path, blob):
    with path.open("xb") as f:
        f.write(blob)
        f.flush()
        os.fsync(f.fileno())
    if path.read_bytes() != blob:
        raise OSError("archive verification failed")


def maintain(project, archive, *, apply=False, expected=None):
    project = Path(project)
    journal = project / "market_input/supply_batch_progress.jsonl"
    if journal.is_symlink() or journal.stat().st_size > LIMIT * 4:
        raise ValueError("invalid journal")
    raw = journal.read_bytes()
    result, reduced = inspect_journal(raw, time.time())
    if expected and result["sha256"] != expected:
        raise RuntimeError("different journal")
    result.update(after_bytes=len(reduced), rotated=False)
    if result["pending"] or len(raw) < ROTATE_AT or not apply:
        return result
    if len(reduced) >= ROTATE_AT:
        raise ValueError("quote ledger capacity alert")
    if not between_windows(project, time.time()):
        result["waiting_for_idle"] = True
        return result
    import msvcrt
    import ctypes
    archive = Path(archive)
    archive.mkdir(exist_ok=True)
    dest = archive / (result["sha256"] + ".jsonl")
    if not dest.exists():
        durable(dest, raw)
    if dest.read_bytes() != raw:
        raise ValueError("archive mismatch")
    tmp = journal.with_name("rotation-" + uuid.uuid4().hex + ".tmp")
    durable(tmp, reduced)
    # All v5 writers take the first-byte lock and are gated by the market window.
    with journal.open("r+b") as f:
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        if f.read() != raw or not between_windows(project, time.time()):
            raise RuntimeError("rotation race")
    # ReplaceFile preserves the active file's DACL and fails if a writer holds it.
    replace = ctypes.WinDLL("kernel32", use_last_error=True).ReplaceFileW
    if not replace(str(journal), str(tmp), None, 0, None, None):
        raise ctypes.WinError(ctypes.get_last_error())
    if journal.read_bytes() != reduced:
        raise RuntimeError("verify rotation")
    result["rotated"] = True
    return result

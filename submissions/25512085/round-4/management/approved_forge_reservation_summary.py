"""Count-only reservation handoff for a future Shop/broker cutover."""
import math
import os
from pathlib import Path
import tempfile
import time

from approved_forge import bounded_json, canonical


def _number(value):
    return type(value) in (int, float) and 0 <= value < math.inf


def sample(source, now):
    """Unreadable, changed, or malformed inputs never become zero."""
    source = Path(source)
    try:
        before = source.stat()
        entries = bounded_json(source, 512 * 1024)
        after = source.stat()
        identity = lambda s: (s.st_dev, s.st_ino, s.st_mtime_ns, s.st_size)
        if identity(before) != identity(after) or not isinstance(entries, dict):
            return None
        if any(not isinstance(row, dict) or not _number(row.get("until")) for row in entries.values()):
            return None
        return sum(row["until"] > now for row in entries.values())
    except (OSError, ValueError, RuntimeError):
        return None


def publish(source, target, clock=time.time):
    """Shop writes into a dedicated protected directory; never copies source rows."""
    now = clock()
    count = sample(source, now)
    target = Path(target)
    if target.resolve() != target.absolute() or target.is_symlink():
        raise ValueError("redirected summary path")
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".reservation-", delete=False) as stream:
            temp = Path(stream.name)
            stream.write(canonical({"schema": 1, "sampled_at": now, "active": count}))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, target)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def zero_reservations(target, now, max_age=10):
    """Worker reads only the summary. Missing, stale or invalid means defer."""
    try:
        summary = bounded_json(target, 512)
        return (isinstance(summary, dict) and set(summary) == {"schema", "sampled_at", "active"}
                and type(summary["schema"]) is int and summary["schema"] == 1
                and _number(summary["sampled_at"]) and 0 <= now - summary["sampled_at"] <= max_age
                and type(summary["active"]) is int and summary["active"] == 0)
    except (OSError, ValueError, RuntimeError):
        return False


def loop(project, stop, log):
    """Independent of model latency; failure leaves the worker fail-closed."""
    project = Path(project)
    source = project / "reserved_units.json"
    dest = project.parent / "tool-forge" / "approved-forge" / "shop-state" / "reservations.json"
    last = None
    while not stop.is_set():
        try:
            publish(source, dest)
            status = "updated"
        except (OSError, ValueError, RuntimeError) as exc:
            status = f"unavailable ({getattr(exc, 'winerror', None) or type(exc).__name__})"
        if status != last:
            log(f"[approved-forge] reservation summary {status}")
            last = status
        stop.wait(3)

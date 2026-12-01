"""Supply-only, count-free handoff from the Shop to the approved-forge worker."""
from functools import wraps
import math
import os
from pathlib import Path
import tempfile
import threading
import time

from approved_forge import bounded_json, canonical

SUPPLY_TOOLS = {"supply_batch", "supply_stock"}
MIN_QUIET = 155  # Covers the current 150-second batch runner limit.
MAX_AGE = 5


def target(project):
    return project.parent / "tool-forge/approved-forge/shop-state/supply-activity.json"


def journal_idle(path, now):
    """Check age and the same byte lock used by live supply_batch; never read rows."""
    import msvcrt
    try:
        if path.is_symlink() or path.resolve(strict=True) != path.absolute():
            return False
        with path.open("rb") as stream:
            before = os.fstat(stream.fileno())
            if not MIN_QUIET <= now - before.st_mtime < math.inf:
                return False
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBRLCK, 1)
            try:
                after = path.stat()
                return (before.st_dev, before.st_ino, before.st_mtime_ns, before.st_size) == (
                    after.st_dev, after.st_ino, after.st_mtime_ns, after.st_size)
            finally:
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
    except (OSError, RuntimeError):
        return False


def snapshot_idle(path, now):
    try:
        doc = bounded_json(path, 512)
        return (isinstance(doc, dict) and set(doc) == {"schema", "sampled_at", "idle"}
                and type(doc["schema"]) is int and doc["schema"] == 1
                and type(doc["sampled_at"]) in (int, float) and 0 <= now - doc["sampled_at"] <= MAX_AGE
                and doc["idle"] is True)
    except (OSError, ValueError, RuntimeError):
        return False


class SupplyActivity:
    def __init__(self, project, *, clock=time.time, mono=time.monotonic, journal_check=journal_idle):
        self.path = target(project)
        self.journal = project / "market_input/supply_batch_progress.jsonl"
        self.clock, self.mono, self.journal_check = clock, mono, journal_check
        self.lock = threading.Lock()
        self.active = 0
        self.last = mono()  # Don't infer pre-restart quiescence.

    def _idle(self, now):
        return not self.active and self.mono() - self.last >= MIN_QUIET and self.journal_check(self.journal, now)

    def idle(self):
        with self.lock:
            return self._idle(self.clock())

    def _publish(self):
        now = self.clock()
        if self.path.resolve() != self.path.absolute() or self.path.is_symlink():
            raise ValueError("redirected supply activity path")
        staged = None
        try:
            with tempfile.NamedTemporaryFile(dir=self.path.parent, prefix=".supply-activity-", delete=False) as stream:
                staged = Path(stream.name)
                stream.write(canonical({"schema": 1, "sampled_at": now, "idle": self._idle(now)}))
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(staged, self.path)
        finally:
            if staged is not None:
                staged.unlink(missing_ok=True)

    def _mark(self, delta):
        with self.lock:
            self.active += delta
            self.last = self.mono()
            try:
                self._publish()
            except (OSError, ValueError, RuntimeError):
                # A failed busy write must not leave a fresh idle proof while starting a tool.
                if delta > 0:
                    self.active -= delta
                    return False
            return True

    def loop(self, stop, log):
        previous = None
        while not stop.is_set():
            try:
                with self.lock:
                    self._publish()
                status = "updated"
            except (OSError, ValueError, RuntimeError):
                status = "unavailable"
            if status != previous:
                log(f"[approved-forge] supply activity summary {status}")
                previous = status
            stop.wait(2)


def track_supply_calls(run):
    @wraps(run)
    def tracked(self, name, mode, *args, **kwargs):
        activity = getattr(self, "forge_supply_activity", None)
        if activity is None or mode != "call" or name not in SUPPLY_TOOLS:
            return run(self, name, mode, *args, **kwargs)
        if not activity._mark(1):
            return {"ok": False, "error": "supply activity handoff unavailable"}
        try:
            return run(self, name, mode, *args, **kwargs)
        finally:
            activity._mark(-1)
    return tracked

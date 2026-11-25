"""Private append-only acceptance evidence. Caller holds one process lock for
the entire lifetime, including recovery and rotation. Use a dedicated root on
a local filesystem with durable fsync/atomic rename (private inherited ACL on
Windows). Do not feed credentials or unapproved input into this storage layer.
"""

import ctypes
from contextlib import nullcontext
from datetime import datetime, timedelta
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import zlib


DB_NAME = "archive.sqlite3"
MAX_EVENT_BYTES = 256 * 1024  # including envelope and final LF
MAX_BLOB_BYTES = 4 * 1024 * 1024
MAX_MONTH_BYTES = 32 * 1024 * 1024
MAX_RESULT_BYTES = 256 * 1024 * 1024  # logical bytes, even after sealing
MAX_OBJECT_BYTES = 256 * 1024 * 1024
MAX_EVENTS = 150_000
MAX_OBJECTS = 25_000
MAX_MONTHS = 240
MIN_FREE_BYTES = 32 * 1024 * 1024
INDEX_BYTES = 32 * 1024 * 1024
_CHUNK = 64 * 1024
_DB_WRITE_HEADROOM = 2 * 1024 * 1024
_ID = re.compile(r"[0-9A-Fa-f]{64}")
_MONTH = re.compile(r"[0-9]{4}-(?:0[1-9]|1[0-2])")
_EPOCH_KST = datetime(1970, 1, 1, 9)


class ArchiveError(RuntimeError):
    """Integrity or archive capacity check failed; evidence is not discarded."""


class LateEventError(ValueError):
    """A new observation targets a month already closed to ingestion."""


def _stat(path, *, directory=False):
    try:
        found = path.lstat()
    except FileNotFoundError:
        return None
    is_kind = stat.S_ISDIR if directory else stat.S_ISREG
    if (not is_kind(found.st_mode)
            or getattr(found, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or (not directory and found.st_nlink != 1)):
        raise ArchiveError(f"unexpected archive path type: {path.name}")
    return found


def _sync_dir(path):
    # Windows publishes new entries via MoveFileExW(WRITE_THROUGH) instead.
    if os.name != "nt":
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _private_dir(path):
    found = _stat(path, directory=True)
    if found is None:
        path.mkdir(mode=0o700)
        _sync_dir(path.parent)
    elif os.name != "nt" and found.st_mode & 0o077:
        raise ArchiveError(f"archive directory must be private: {path.name}")


def _publish(src, dst):
    if _stat(dst) is not None:
        raise ArchiveError(f"archive destination already exists: {dst.name}")
    if os.name == "nt":
        from ctypes import wintypes

        move = ctypes.WinDLL("kernel32", use_last_error=True).MoveFileExW
        move.argtypes = (wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD)
        move.restype = wintypes.BOOL
        if not move(str(src), str(dst), 0x8):  # MOVEFILE_WRITE_THROUGH, no replace
            raise ctypes.WinError(ctypes.get_last_error())
    else:
        src.rename(dst)
    _sync_dir(dst.parent)


def _write_tail(path, offset, tail):
    fd = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "r+b") as stream:
        if stream.seek(0, os.SEEK_END) != offset:
            raise ArchiveError(f"archive offset changed: {path.name}")
        if stream.write(tail) != len(tail):
            raise ArchiveError(f"short archive write: {path.name}")
        stream.flush()
        os.fsync(stream.fileno())


def _prefix(path, start, expected):
    found = _stat(path)
    size = found.st_size if found else 0
    if size < start or size > start + len(expected):
        raise ArchiveError(f"unexpected archive length: {path.name}")
    length = size - start
    if length:
        with path.open("rb") as stream:
            stream.seek(start)
            if stream.read(length) != expected[:length]:
                raise ArchiveError(f"nonmatching archive tail: {path.name}")
    return size


def _month(at):
    if type(at) is not int or not 0 <= at <= 253402268399:
        raise ValueError("timestamp must be nonnegative Unix seconds in KST date range")
    local = _EPOCH_KST + timedelta(seconds=at)
    return f"{local.year:04d}-{local.month:02d}"


def _line(id, at, data):
    if type(id) is not str or not _ID.fullmatch(id):
        raise ValueError("event id must be 64 hex characters")
    if type(data) is not dict:
        raise ValueError("event data must be a JSON object")
    nodes = chars = 0

    def validate(value, depth):
        nonlocal nodes, chars
        nodes += 1
        if depth > 24 or nodes > 16_384:
            raise ValueError("event nesting or item limit exceeded")
        kind = type(value)
        if kind is dict:
            for key, item in value.items():
                if type(key) is not str:
                    raise ValueError("event keys must be strings")
                validate(key, depth + 1)
                validate(item, depth + 1)
        elif kind is list:
            for item in value:
                validate(item, depth + 1)
        elif kind is str:
            chars += len(value)
            if chars > MAX_EVENT_BYTES:
                raise ValueError("event string budget exceeded")
        elif kind is int:
            if not -(2**63) <= value < 2**63:
                raise ValueError("event integers must fit signed 64 bits")
        elif kind is float:
            if not math.isfinite(value):
                raise ValueError("event floats must be finite")
        elif value is not None and kind is not bool:
            raise ValueError("event values must be JSON types")

    validate(data, 0)
    try:
        line = (json.dumps({"id": id, "at": at, "data": data}, ensure_ascii=False,
                           allow_nan=False, separators=(",", ":"), sort_keys=True)
                + "\n").encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValueError("event strings must contain valid Unicode") from exc
    if len(line) > MAX_EVENT_BYTES:
        raise ValueError("event byte limit exceeded")
    return line


class Archive:
    """Canonical UTF-8 JSONL partitioned by observation month (fixed UTC+09).

    Existing events replay by canonical SHA-256, even after sealing. New
    observations earlier than the durable rotation cutoff are rejected (also
    when their month was empty). A failed I/O call may have committed; retry
    with the same ID/bytes, never create a substitute ID. The SQLite journal
    temporarily contains at most one event line; committed events are hashes.
    """

    def __init__(self, root: Path):
        self.root = Path(os.path.abspath(root))
        self.results = self.root / "results"
        self.objects = self.root / "objects"
        _private_dir(self.root)
        _private_dir(self.results)
        _private_dir(self.objects)
        db = self.root / DB_NAME
        for suffix in ("-journal", "-wal", "-shm"):
            _stat(self.root / (DB_NAME + suffix))
        self._db = None
        if _stat(db) is None:
            self._require_empty()
            self._space()
            empty = self.root / ".new-index.tmp"
            if _stat(empty) is not None and empty.stat().st_size != 0:
                raise ArchiveError("nonempty new-index stage")
            _write_tail(empty, 0, b"")
            _publish(empty, db)
        try:
            self._db = sqlite3.connect(db)
            self._db.execute("PRAGMA synchronous=EXTRA")
            self._db.execute("PRAGMA journal_mode=DELETE")
            self._db.execute("PRAGMA secure_delete=ON")
            version = self._db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                self._require_empty()
                self._space()
                self._db.executescript("""
                    PRAGMA page_size=4096;
                    BEGIN IMMEDIATE;
                    CREATE TABLE meta (slot INTEGER PRIMARY KEY CHECK(slot=1), cutoff TEXT NOT NULL);
                    INSERT INTO meta VALUES (1, '0000-00');
                    CREATE TABLE months (month TEXT PRIMARY KEY, bytes INTEGER NOT NULL,
                        rows INTEGER NOT NULL, state TEXT NOT NULL, sha BLOB);
                    CREATE TABLE events (id BLOB PRIMARY KEY, sha BLOB NOT NULL,
                        month TEXT NOT NULL, offset INTEGER NOT NULL) WITHOUT ROWID;
                    CREATE TABLE pending_event (slot INTEGER PRIMARY KEY CHECK(slot=1),
                        month TEXT NOT NULL, offset INTEGER NOT NULL, line BLOB NOT NULL);
                    CREATE TABLE objects (sha BLOB PRIMARY KEY, bytes INTEGER NOT NULL) WITHOUT ROWID;
                    CREATE TABLE object_totals (slot INTEGER PRIMARY KEY CHECK(slot=1),
                        rows INTEGER NOT NULL, bytes INTEGER NOT NULL);
                    INSERT INTO object_totals VALUES (1, 0, 0);
                    CREATE TABLE pending_blob (slot INTEGER PRIMARY KEY CHECK(slot=1),
                        sha BLOB NOT NULL, bytes INTEGER NOT NULL);
                    PRAGMA user_version=1;
                    COMMIT;
                """)
                _sync_dir(self.root)
            elif version != 1:
                raise ArchiveError("unsupported archive index version")
            page_size = self._db.execute("PRAGMA page_size").fetchone()[0]
            pages = self._db.execute(f"PRAGMA max_page_count={INDEX_BYTES // page_size}").fetchone()[0]
            if pages * page_size > INDEX_BYTES:
                raise ArchiveError("archive index exceeds byte limit")
            self._recover_event()
            pending = self._db.execute("SELECT sha, bytes FROM pending_blob").fetchone()
            if pending is not None:
                self._finish_blob(*pending)
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        if self._db is not None:
            self._db.close()
            self._db = None

    def _require_empty(self):
        if any(next(path.iterdir(), None) is not None for path in (self.results, self.objects)):
            raise ArchiveError("archive artifacts exist without an initialized index")

    def _space(self, additional=0):
        if shutil.disk_usage(self.root).free < MIN_FREE_BYTES + _DB_WRITE_HEADROOM + additional:
            raise ArchiveError("insufficient archive free space")

    def _result(self, month):
        if not _MONTH.fullmatch(month):
            raise ArchiveError("invalid indexed archive month")
        return self.results / f"{month}.jsonl"

    def _recover_event(self):
        pending = self._db.execute("SELECT month, offset, line FROM pending_event").fetchone()
        if pending is None:
            return
        month, offset, line = pending
        path = self._result(month)
        indexed = self._db.execute("SELECT bytes, state FROM months WHERE month=?", (month,)).fetchone()
        if (indexed != (offset, "open") or not 0 < len(line) <= MAX_EVENT_BYTES
                or offset < 0 or offset + len(line) > MAX_MONTH_BYTES):
            raise ArchiveError("invalid event reservation")
        try:
            payload = json.loads(line)
            raw_id = bytes.fromhex(payload["id"])
            if _month(payload["at"]) != month or _line(
                    payload["id"], payload["at"], payload["data"]) != line:
                raise ValueError("invalid journal envelope")
        except (UnicodeError, ValueError, KeyError, TypeError, RecursionError) as exc:
            raise ArchiveError("invalid event journal") from exc
        if _stat(path.with_suffix(".jsonl.gz")) is not None:
            raise ArchiveError("gzip exists beside a pending event")
        size = _prefix(path, offset, line)
        self._space(offset + len(line) - size)
        if _stat(path) is None:
            empty = self.results / ".new-month.tmp"
            if _stat(empty) is not None and empty.stat().st_size != 0:
                raise ArchiveError("nonempty new-month stage")
            _write_tail(empty, 0, b"")
            _publish(empty, path)
        _write_tail(path, size, line[size - offset:])
        _sync_dir(self.results)
        with self._db:
            self._db.execute("INSERT INTO events VALUES (?, ?, ?, ?)",
                             (raw_id, hashlib.sha256(line).digest(), month, offset))
            self._db.execute("UPDATE months SET bytes=bytes+?, rows=rows+1 WHERE month=?", (len(line), month))
            self._db.execute("DELETE FROM pending_event")

    def event(self, id: str, at: int, data: dict) -> bool:
        """Return True for a new event, False for a canonical identical replay.

        The ID's hex spelling is part of its canonical record; changing just
        the case of an existing ID is a conflict, not a separate event.
        """
        month = _month(at)
        line = _line(id, at, data)
        raw_id = bytes.fromhex(id)
        self._recover_event()
        seen = self._db.execute("SELECT sha,month,offset FROM events WHERE id=?", (raw_id,)).fetchone()
        if seen is not None:
            if seen[0] != hashlib.sha256(line).digest():
                raise ValueError("event id reused for different canonical bytes")
            self._check_replay(month, seen, line)
            return False
        if month < self._db.execute("SELECT cutoff FROM meta WHERE slot=1").fetchone()[0]:
            raise LateEventError(f"archive month is closed: {month}")
        path = self._result(month)
        indexed = self._db.execute("SELECT bytes, state FROM months WHERE month=?", (month,)).fetchone()
        offset = indexed[0] if indexed else 0
        if ((indexed and indexed[1] != "open") or _stat(path.with_suffix(".jsonl.gz")) is not None):
            raise ArchiveError("archive month is not open")
        found = _stat(path)
        if (found is None and offset != 0) or (found is not None and
                (indexed is None or found.st_size != offset)):
            raise ArchiveError("unexpected monthly source length or unindexed file")
        months, size, rows = self._db.execute(
            "SELECT count(*), coalesce(sum(bytes),0), coalesce(sum(rows),0) FROM months"
        ).fetchone()
        if (offset + len(line) > MAX_MONTH_BYTES or size + len(line) > MAX_RESULT_BYTES
                or rows >= MAX_EVENTS or (indexed is None and months >= MAX_MONTHS)):
            raise ArchiveError("archive result capacity exceeded")
        self._space(len(line) * 2)
        with self._db:
            if indexed is None:
                self._db.execute("INSERT INTO months VALUES (?, 0, 0, 'open', NULL)", (month,))
            self._db.execute("INSERT INTO pending_event VALUES (1, ?, ?, ?)", (month, offset, line))
        self._recover_event()
        return True

    def _check_replay(self, month, seen, line):
        size, state = self._db.execute("SELECT bytes,state FROM months WHERE month=?", (month,)).fetchone()
        _, indexed_month, offset = seen
        if indexed_month != month or not 0 <= offset <= size - len(line):
            raise ArchiveError("invalid indexed event location")
        source = self._result(month)
        if state in ("cleanup", "sealed"):
            self._check_gzip_path(source.with_suffix(".jsonl.gz"), size)
            return  # sealed bytes were verified; do not decompress on timer replay
        found = _stat(source)
        if found is None or found.st_size != size:
            raise ArchiveError("indexed monthly source is missing or differs in length")
        with source.open("rb") as stream:
            stream.seek(offset)
            if stream.read(len(line)) != line:
                raise ArchiveError("indexed event bytes differ")

    def _object_path(self, sha):
        if not isinstance(sha, bytes) or len(sha) != 32:
            raise ArchiveError("invalid indexed archive object hash")
        return self.objects / sha.hex()

    def _finish_blob(self, sha, size):
        final = self._object_path(sha)
        found = _stat(final)
        if found is None:
            return False
        if found.st_size != size or not 0 <= size <= MAX_BLOB_BYTES:
            raise ArchiveError("archive object length mismatch")
        digest, _, _ = self._measure(final, False, size)
        if digest != sha:
            raise ArchiveError("archive object hash mismatch")
        if _stat(self.objects / ".blob.tmp") is not None:
            raise ArchiveError("archive object and stage both exist")
        self._space()
        _sync_dir(self.objects)
        with self._db:
            self._db.execute("INSERT INTO objects VALUES (?, ?)", (sha, size))
            self._db.execute("UPDATE object_totals SET rows=rows+1, bytes=bytes+? WHERE slot=1", (size,))
            self._db.execute("DELETE FROM pending_blob")
        return True

    def blob(self, data: bytes) -> str:
        """Store an immutable raw blob and return its lowercase SHA-256 hex."""
        if type(data) is not bytes or len(data) > MAX_BLOB_BYTES:
            raise ValueError("object must be bytes within the blob byte limit")
        sha = hashlib.sha256(data).digest()
        final = self._object_path(sha)
        indexed = self._db.execute("SELECT bytes FROM objects WHERE sha=?", (sha,)).fetchone()
        if indexed is not None:
            if indexed[0] != len(data) or _stat(final) is None or _prefix(final, 0, data) != len(data):
                raise ArchiveError("indexed object is missing or differs")
            return sha.hex()
        pending = self._db.execute("SELECT sha, bytes FROM pending_blob").fetchone()
        stage = self.objects / ".blob.tmp"
        if pending is not None:
            if self._finish_blob(*pending):
                if pending == (sha, len(data)):
                    return sha.hex()
                pending = None
            elif pending != (sha, len(data)):
                raise ArchiveError("incomplete object reservation; retry its original bytes first")
        if pending is None:
            if _stat(final) is not None or _stat(stage) is not None:
                raise ArchiveError("unindexed object or stage")
            # Count stored blobs without scanning the objects directory or
            # repeatedly summing the full object index.
            totals = self._db.execute("SELECT rows, bytes FROM object_totals").fetchone()
            if totals[0] >= MAX_OBJECTS or totals[1] + len(data) > MAX_OBJECT_BYTES:
                raise ArchiveError("archive object capacity exceeded")
            self._space(len(data))
            with self._db:
                self._db.execute("INSERT INTO pending_blob VALUES (1, ?, ?)", (sha, len(data)))
        offset = _prefix(stage, 0, data)
        self._space(len(data) - offset)
        _write_tail(stage, offset, data[offset:])
        _publish(stage, final)
        if not self._finish_blob(sha, len(data)):
            raise ArchiveError("published object is missing")
        return sha.hex()

    @staticmethod
    def _measure(path, compressed, limit, reference=None):
        digest = hashlib.sha256()
        size = rows = 0
        opener = gzip.open if compressed else Path.open
        try:
            compare = reference.open("rb") if reference is not None else nullcontext()
            with compare as original, opener(path, "rb") as stream:
                while chunk := stream.read(_CHUNK):
                    size += len(chunk)
                    if size > limit:
                        raise ArchiveError(f"archive measurement exceeded bound: {path.name}")
                    if original is not None and original.read(len(chunk)) != chunk:
                        raise ArchiveError("published gzip differs byte-for-byte from source")
                    rows += chunk.count(b"\n")
                    digest.update(chunk)
                if original is not None and original.read(1):
                    raise ArchiveError("gzip ended before source EOF")
        except (EOFError, gzip.BadGzipFile, zlib.error) as exc:
            raise ArchiveError("invalid compressed archive") from exc
        return digest.digest(), size, rows

    @staticmethod
    def _gzip_bound(size):
        return size + size // 16 + _CHUNK

    def _check_gzip_path(self, path, size):
        found = _stat(path)
        if found is None or not 20 <= found.st_size <= self._gzip_bound(size):
            raise ArchiveError("sealed gzip is missing or outside size bounds")

    def _audit_month(self, path, month, size, rows):
        digest = hashlib.sha256()
        offset = count = 0
        with path.open("rb") as stream:
            while line := stream.readline(MAX_EVENT_BYTES + 1):
                if (len(line) > MAX_EVENT_BYTES or not line.endswith(b"\n")
                        or offset + len(line) > size or count >= rows):
                    raise ArchiveError("invalid monthly record boundary")
                try:
                    id = json.loads(line)["id"]
                    if type(id) is not str or not _ID.fullmatch(id):
                        raise ValueError("invalid id")
                except (UnicodeError, ValueError, KeyError, TypeError, RecursionError) as exc:
                    raise ArchiveError("invalid monthly record") from exc
                indexed = self._db.execute(
                    "SELECT sha, month, offset FROM events WHERE id=?", (bytes.fromhex(id),)
                ).fetchone()
                if indexed != (hashlib.sha256(line).digest(), month, offset):
                    raise ArchiveError("monthly record differs from index")
                digest.update(line)
                offset += len(line)
                count += 1
        if (offset, count) != (size, rows):
            raise ArchiveError("monthly source differs from indexed byte or row count")
        return digest.digest(), size, rows

    def _seal(self, month, size, rows, state, saved_sha):
        source = self._result(month)
        target = source.with_suffix(".jsonl.gz")
        stage = self.results / ".rotate.tmp"
        if not 0 < size <= MAX_MONTH_BYTES or not 0 < rows <= MAX_EVENTS:
            raise ArchiveError("invalid indexed monthly archive size")
        found = _stat(source)
        if found is not None and found.st_size != size:
            raise ArchiveError("unexpected monthly source length before sealing")
        if state == "closing":
            if found is None:
                raise ArchiveError("monthly source is missing before sealing")
            original = self._audit_month(source, month, size, rows)
            if _stat(target) is None:
                # Conservative bound for gzip level 6, all pending content
                # is derived and retryable from the still-intact source.
                bound = self._gzip_bound(size)
                self._space(bound)
                if _stat(stage) is not None:
                    stage.unlink()
                fd = os.open(stage, os.O_EXCL | os.O_CREAT | os.O_WRONLY | getattr(os, "O_BINARY", 0), 0o600)
                with os.fdopen(fd, "wb") as raw:
                    with gzip.GzipFile(filename="", mode="wb", fileobj=raw, compresslevel=6, mtime=0) as gz:
                        with source.open("rb") as stream:
                            shutil.copyfileobj(stream, gz, _CHUNK)
                    raw.flush()
                    os.fsync(raw.fileno())
                if stage.stat().st_size > bound or self._measure(stage, True, size) != original:
                    raise ArchiveError("staged gzip does not match monthly source")
                _publish(stage, target)
            self._check_gzip_path(target, size)
            if self._measure(target, True, size, reference=source) != original:
                raise ArchiveError("published gzip does not match monthly source")
            _sync_dir(self.results)
            saved_sha = original[0]
            with self._db:
                self._db.execute("UPDATE months SET state='cleanup', sha=? WHERE month=?", (saved_sha, month))
        elif state == "cleanup":
            expected = saved_sha, size, rows
            self._check_gzip_path(target, size)
            if self._measure(target, True, size) != expected:
                raise ArchiveError("sealed gzip is missing or differs")
            if found is not None and self._measure(source, False, size) != expected:
                raise ArchiveError("monthly source differs from verified sealed gzip")
        else:
            raise ArchiveError("invalid monthly rotation state")
        if found is not None:
            if os.name == "nt":
                # Durably remove the public monthly name before committing
                # state. A rollback of the hidden file's unlink is harmless.
                retired = self.results / f".retired-{month}.tmp"
                _publish(source, retired)
            else:
                source.unlink()
        if os.name == "nt":
            self._remove_retired(month, saved_sha, size, rows)
        _sync_dir(self.results)
        with self._db:
            self._db.execute("UPDATE months SET state='sealed' WHERE month=?", (month,))

    def _remove_retired(self, month, sha, size, rows):
        self._result(month)  # validate before constructing the private path
        path = self.results / f".retired-{month}.tmp"
        found = _stat(path)
        if found is not None:
            target = self._result(month).with_suffix(".jsonl.gz")
            self._check_gzip_path(target, size)
            expected = sha, size, rows
            if (found.st_size != size or self._measure(path, False, size) != expected
                    or self._measure(target, True, size) != expected):
                raise ArchiveError("retired source differs from sealed gzip")
            path.unlink()

    def rotate(self, now: int) -> None:
        """Seal months earlier than the KST month of now; cutoff never retreats."""
        cutoff = _month(now)
        self._recover_event()
        saved = self._db.execute("SELECT cutoff FROM meta WHERE slot=1").fetchone()[0]
        if cutoff > saved:
            self._space()
            with self._db:
                self._db.execute("UPDATE meta SET cutoff=? WHERE slot=1", (cutoff,))
        else:
            cutoff = saved
        if os.name == "nt":
            for path in self.results.glob(".retired-*.tmp"):
                month = path.name[len(".retired-"):-len(".tmp")]
                retired = self._db.execute(
                    "SELECT sha,bytes,rows FROM months WHERE month=? AND state IN ('cleanup','sealed')",
                    (month,),
                ).fetchone()
                if retired is None:
                    raise ArchiveError("unindexed retired source")
                self._remove_retired(month, *retired)
        while True:
            row = self._db.execute(
                "SELECT month, bytes, rows, state, sha FROM months "
                "WHERE month<? AND state!='sealed' ORDER BY month LIMIT 1", (cutoff,)
            ).fetchone()
            if row is None:
                return
            self._space()
            if row[3] == "open":
                with self._db:
                    self._db.execute("UPDATE months SET state='closing' WHERE month=?", (row[0],))
                row = (*row[:3], "closing", row[4])
            self._seal(*row)

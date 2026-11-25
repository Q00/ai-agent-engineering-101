"""Root-sealed nomination for offline evaluation only; never executes a candidate.

Layout (main installer provisions, no automatic creation):
  /var/lib/onjongil-acceptance-intake/  root:1002 0750
    register.py                       root:root 0555 (this reviewed module)
    baseline.py                       root:1002 0440 (exact pinned v11)
    jobs/, objects/                   root:1002 0750
    current, jobs/*.json, objects/*.py root:1002 0440 (created by CLI)

After reviewing the exact diff, from an unprivileged shell which can read the
private reviewed candidate, invoke:
  sudo /usr/bin/python3 -I -B -S /var/lib/onjongil-acceptance-intake/register.py \
    --source-sha256 <v11-sha> --candidate-sha256 <reviewed-sha> \
    --expect-current <legacy-or-generation-id> --confirm-evaluation-only < reviewed.py

Shell redirection opens the input as the operator, not via a root pathname
argument. Do not run the working-tree copy as root. The allowed static edit
surface is deliberately *smaller* than arbitrary reviewed Python: only pure
guards in the original run/if suites may be changed as documented below.
Still evaluate only in the frozen fixture sandbox. The spool never contains a
test verdict, deployment authority, or model invocation.
"""

import sys

if __name__ == "__main__" and not (
        sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode):
    raise SystemExit("run only the installed root-owned register.py with -I -B -S")

import argparse
import ast
from contextlib import contextmanager
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import time
import tokenize


INTAKE = Path("/var/lib/onjongil-acceptance-intake")
SOURCE = "0e6b0cfb6b36e7f315368d914712ee15ee5c17299231e75be76a496d2630ed93"
VERSION = 11
SHOP_GROUP = 1002
MAX_SOURCE_BYTES = 16_000
MAX_JOBS = 64
_MAX_MANIFEST = 1024
_HEX = re.compile(r"[0-9a-f]{64}")
_FIELDS = {"task", "task_id", "data", "sku", "unit", "id", "until", "qty",
           "min_grade", "grade", "history", "context_id", "text", "you",
           "them", "checkouts", "total_price"}
# The pinned handler uses plain JSON-like observations under these bindings.
# Copying a baseline attribute read does not authorize new receivers/calls.
_DATA_BINDINGS = {"args", "reserved", "us"}
_EXPR = (ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Not, ast.Compare,
         ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.In, ast.NotIn,
         ast.Is, ast.IsNot, ast.IfExp, ast.Tuple, ast.Constant, ast.Load)


class NominationError(ValueError):
    """Invalid scope, stale generation, unsafe spool, or exhausted capacity."""


def _require(condition, message):
    if not condition:
        raise NominationError(message)


def _hex(value):
    return type(value) is str and _HEX.fullmatch(value) is not None


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _canonical(record):
    return (json.dumps(record, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=True, allow_nan=False) + "\n").encode("ascii")


def _lstat(path):
    return path.lstat()


def _file_stat(fd, path):
    return os.fstat(fd)


def _parents(root):
    return reversed(root.parents)


def _directory(path, exact=False):
    st = _lstat(path)
    _require(stat.S_ISDIR(st.st_mode) and st.st_uid == 0 and
             (stat.S_IMODE(st.st_mode) == 0o750 and st.st_gid == SHOP_GROUP
              if exact else st.st_mode & 0o022 == 0),
             "unsafe intake directory")


def _layout(root, allow_missing=False):
    root = Path(root)
    _require(root.is_absolute() and ".." not in root.parts and root != Path(root.anchor),
             "invalid intake directory path")
    for parent in _parents(root):
        _directory(parent)
    try:
        _directory(root, exact=True)
    except FileNotFoundError:
        if allow_missing:
            return None
        raise
    for name in ("jobs", "objects"):
        _directory(root / name, exact=True)
    return root


def _sealed(st, mode, group, cap):
    _require(stat.S_ISREG(st.st_mode) and st.st_uid == 0 and st.st_gid == group
             and stat.S_IMODE(st.st_mode) == mode and st.st_nlink == 1
             and 0 < st.st_size <= cap, "unsafe or oversized intake file")


def _open_read(path):
    return os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)


def _read(path, cap, missing=False):
    try:
        # Refuse special files before opening them, then verify the opened
        # descriptor independently. Current may be atomically replaced by root.
        _sealed(_lstat(path), 0o440, SHOP_GROUP, cap)
        fd = _open_read(path)
    except FileNotFoundError:
        if missing:
            return None
        raise
    with os.fdopen(fd, "rb") as f:
        st = _file_stat(f.fileno(), path)
        _sealed(st, 0o440, SHOP_GROUP, cap)
        raw = f.read(cap + 1)
        _require(len(raw) == st.st_size, "intake file length changed")
    return raw


def _decode(raw):
    def reject_constant(_):
        raise NominationError("nonfinite value in intake manifest")

    try:
        value = json.loads(raw, parse_constant=reject_constant)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise NominationError("invalid intake manifest JSON") from exc
    _require(type(value) is dict, "invalid intake manifest type")
    return value


def _record(value):
    _require(type(value) is dict and value.keys() == {"id", "source", "candidate", "registered", "version"}
             and _hex(value["id"]) and value["source"] == SOURCE and _hex(value["candidate"])
             and value["candidate"] != SOURCE and type(value["version"]) is int and value["version"] == VERSION
             and type(value["registered"]) is int and 0 < value["registered"] <= 253402300799,
             "invalid nomination receipt")
    return value


def _job(root, candidate, missing=False):
    _require(_hex(candidate), "invalid candidate hash")
    raw = _read(root / "jobs" / f"{candidate}.json", _MAX_MANIFEST, missing=missing)
    if raw is None:
        return None
    manifest = _decode(raw)
    identity = manifest.pop("id", None)
    _require(manifest.keys() == {"source", "candidate", "registered", "version", "previous"}
             and (manifest["previous"] == "legacy" or _hex(manifest["previous"]))
             and manifest["candidate"] == candidate
             and identity == _sha(_canonical(manifest)), "invalid nomination manifest digest")
    previous = manifest.pop("previous")
    receipt = _record(dict(manifest, id=identity))
    _require(raw == _canonical(dict(receipt, previous=previous)), "noncanonical nomination manifest")
    return receipt, previous


def _head(root):
    raw = _read(root / "current", _MAX_MANIFEST, missing=True)
    if raw is None:
        return None
    record = _record(_decode(raw))
    _require(raw == _canonical(record) and _job(root, record["candidate"])[0] == record,
             "current pointer differs from immutable nomination")
    return record


def _candidate(root, candidate):
    _require(_hex(candidate), "invalid candidate hash")
    raw = _read(root / "objects" / f"{candidate}.py", MAX_SOURCE_BYTES)
    _require(_sha(raw) == candidate, "candidate bytes differ from reviewed hash")
    return raw


def _baseline(root):
    raw = _read(root / "baseline.py", MAX_SOURCE_BYTES)
    _require(_sha(raw) == SOURCE, "intake baseline is not the pinned v11")
    return raw


def active(root=INTAKE) -> dict | None:
    """Return the validated root-sealed current receipt (not a result), or None."""
    root = _layout(root, allow_missing=True)
    if root is None:
        return None
    _baseline(root)
    record = _head(root)
    if record is not None:
        _candidate(root, record["candidate"])
    return record


def source_bytes(record, root=INTAKE) -> bytes:
    """Return hash- and scope-checked bytes for a sealed receipt, even after CAS advances.

    The caller must check active() again before publishing an evaluation;
    this immutable artifact read does not imply that the generation is current.
    """
    record = _record(record)
    root = _layout(root)
    _require(_job(root, record["candidate"])[0] == record, "unknown nomination receipt")
    raw = _candidate(root, record["candidate"])
    _scope(_baseline(root), raw)
    return raw


def _tree(raw):
    _require(type(raw) is bytes and 0 < len(raw) <= MAX_SOURCE_BYTES, "source byte limit")
    try:
        encoding, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
        _require(encoding == "utf-8", "only plain UTF-8 source is allowed")
        tree = ast.parse(raw.decode("utf-8"), mode="exec")
        _require(sum(1 for _ in ast.walk(tree)) <= 12_000, "source syntax limit")
    except (SyntaxError, UnicodeError, RecursionError) as exc:
        raise NominationError("invalid candidate syntax") from exc
    return tree


def _run(tree):
    found = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "run"]
    _require(len(found) == 1, "one sales_handler entrypoint is required")
    fn, = found
    a = fn.args
    _require([arg.arg for arg in a.args] == ["args", "kit"] and not
             (a.posonlyargs or a.vararg or a.kwonlyargs or a.kwarg or a.defaults or fn.decorator_list),
             "expected def run(args, kit)")
    return fn


def _same(left, right):
    return ast.dump(left, include_attributes=False) == ast.dump(right, include_attributes=False)


def _key(node):
    return isinstance(node, ast.Constant) and (
        type(node.value) is str and node.value in _FIELDS
        or type(node.value) is int and 0 <= node.value <= 31
    )


def _data_binding(node):
    return isinstance(node, ast.Name) and node.id in _DATA_BINDINGS and isinstance(node.ctx, ast.Load)


def _lookup(node, depth=0):
    if depth > 4:
        return False
    if isinstance(node, ast.Call):
        f = node.func
        return (isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "args"
                and f.attr == "get" and not node.keywords
                and len(node.args) == 1 and _key(node.args[0]) and type(node.args[0].value) is str)
    if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Load) and _key(node.slice):
        return _data_binding(node.value) or _lookup(node.value, depth + 1)
    return False


def _pure(node):
    # Only read existing plain JSON-like handler data; no arbitrary receivers,
    # object introspection, or general calls. Nonempty strings are not allowed
    # as guard constants (e.g. no hard-coded order or fixture labels).
    todo = [node]
    count = 0
    while todo:
        item = todo.pop()
        count += 1
        if count > 100:
            return False
        if _lookup(item):
            continue
        if type(item) not in _EXPR:
            return False
        if isinstance(item, ast.Constant):
            v = item.value
            if not (v is None or type(v) is bool or type(v) is int and 0 <= v <= 10**9
                    or v == ""):
                return False
        todo.extend(ast.iter_child_nodes(item))
    return True


def _early_exit(stmt):
    if not (isinstance(stmt, ast.If) and not stmt.orelse and len(stmt.body) == 1
            and isinstance(stmt.body[0], ast.Return) and _pure(stmt.test)):
        return False
    result = stmt.body[0].value
    if not isinstance(result, ast.Dict) or len(result.keys) != 2:
        return False
    values = {}
    for key, value in zip(result.keys, result.values):
        if not (isinstance(key, ast.Constant) and type(key.value) is str and isinstance(value, ast.Constant)
                and type(value.value) is str):
            return False
        values[key.value] = value.value
    return (values.keys() == {"state", "reply"} and values["state"] == "completed"
            and 0 < len(values["reply"]) <= 512)


def _scope(baseline, candidate):
    """Preserve imports, bindings, nested helpers and all original effect code.

    Allow up to eight edits: insert a pure early reply or narrow an existing
    `if` condition with `original and <pure test>` in run's if suites. Original
    operands and all original statements remain exact and ordered. This is not
    a proof of business safety and does not make execution outside a sandbox safe.
    """
    base, new = _tree(baseline), _tree(candidate)
    old_run, new_run = _run(base), _run(new)
    old_body, old_run.body = old_run.body, []
    new_body, new_run.body = new_run.body, []
    changes = 0

    def changed():
        nonlocal changes
        changes += 1
        _require(changes <= 8, "too many evaluation-scope edits")

    def lexical_match(old, proposed):
        if _same(old, proposed):
            return True
        if not (isinstance(old, ast.If) and isinstance(proposed, ast.If)):
            return False
        cond = proposed.test
        return _same(old.test, cond) or (
            isinstance(cond, ast.BoolOp) and isinstance(cond.op, ast.And) and len(cond.values) == 2
            and _same(old.test, cond.values[0]) and _pure(cond.values[1])
        )

    def suite(old, proposed):
        index = 0
        for stmt in old:
            while index < len(proposed) and not lexical_match(stmt, proposed[index]):
                _require(_early_exit(proposed[index]), "candidate changes the frozen I/O scaffold")
                changed()
                index += 1
            _require(index < len(proposed), "candidate removes original code")
            other = proposed[index]
            if not _same(stmt, other):
                if not _same(stmt.test, other.test):
                    changed()
                suite(stmt.body, other.body)
                suite(stmt.orelse, other.orelse)
            index += 1
        for other in proposed[index:]:
            _require(_early_exit(other), "candidate adds code outside evaluation scope")
            changed()

    try:
        _require(_same(base, new), "candidate changes the module or entrypoint")
        suite(old_body, new_body)
    except RecursionError as exc:
        raise NominationError("source nesting limit") from exc
    _require(changes > 0, "no in-scope behavior change")


def _sync_dir(path):
    fd = os.open(path, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY | os.O_CLOEXEC)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


@contextmanager
def _writer(root):
    import fcntl

    fd = os.open(root, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY | os.O_CLOEXEC)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def _seal(fd):
    os.fchown(fd, 0, SHOP_GROUP)
    os.fchmod(fd, 0o440)


def _publish(root, dest, raw, replace=False):
    stage = root / ".stage"
    try:
        st = _lstat(stage)
    except FileNotFoundError:
        pass
    else:
        _require(stat.S_ISREG(st.st_mode) and st.st_uid == 0 and st.st_nlink == 1
                 and stat.S_IMODE(st.st_mode) in (0o600, 0o440), "unsafe nomination scratch")
        stage.unlink()
    if not replace:
        try:
            _lstat(dest)
        except FileNotFoundError:
            pass
        else:
            raise NominationError("refusing to replace immutable nomination")
    fd = os.open(stage, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(raw)
        f.flush()
        _seal(f.fileno())
        os.fsync(f.fileno())
    os.replace(stage, dest)
    _sync_dir(dest.parent)
    if dest.parent != root:
        _sync_dir(root)


def _room(path, suffix):
    with os.scandir(path) as entries:
        for count, entry in enumerate(entries, 1):
            _require(count < MAX_JOBS, "nomination spool is full; no records were purged")
            _require(entry.name.endswith(suffix) and _hex(entry.name[:-len(suffix)]),
                     "unexpected intake artifact name")


def _register(raw, *, source, candidate, expect, root=INTAKE, now=None):
    _require(source == SOURCE and _hex(candidate) and candidate != SOURCE
             and (expect == "legacy" or _hex(expect)), "invalid review pins or generation")
    _require(type(raw) is bytes and 0 < len(raw) <= MAX_SOURCE_BYTES and _sha(raw) == candidate,
             "stdin bytes differ from the reviewed candidate")
    root = _layout(root)
    with _writer(root):
        current = _head(root)
        base = _baseline(root)
        if current is not None:
            _candidate(root, current["candidate"])
        _scope(base, raw)
        existing = _job(root, candidate, missing=True)
        generation = "legacy" if current is None else current["id"]
        if existing is not None:
            receipt, previous = existing
            _require(_candidate(root, candidate) == raw, "stored candidate differs from stdin")
            if current == receipt or previous != generation:
                _require(current is not None, "current nomination is missing")
                _sync_dir(root)
                return current  # replay or obsolete nomination: never reactivate
            _require(expect == generation, "current generation changed")
            # Recover a job published before the current pointer was replaced.
            _sync_dir(root / "objects")
            _sync_dir(root / "jobs")
        else:
            _require(expect == generation, "current generation changed")
            _room(root / "jobs", ".json")
            obj = root / "objects" / f"{candidate}.py"
            if _read(obj, MAX_SOURCE_BYTES, missing=True) is None:
                _room(root / "objects", ".py")
                _publish(root, obj, raw)
            else:
                _require(_candidate(root, candidate) == raw, "staged candidate differs from stdin")
                _sync_dir(root / "objects")
            fields = dict(source=source, candidate=candidate, registered=int(time.time()) if now is None else now,
                          version=VERSION, previous=generation)
            receipt = _record(dict({k: v for k, v in fields.items() if k != "previous"},
                                   id=_sha(_canonical(fields))))
            _publish(root, root / "jobs" / f"{candidate}.json", _canonical(dict(fields, id=receipt["id"])))
        _publish(root, root / "current", _canonical(receipt), replace=True)
        return receipt


def _main():
    try:
        _require(sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode
                 and Path(__file__) == INTAKE / "register.py" and getattr(os, "geteuid", lambda: -1)() == 0,
                 "run only the installed root-owned register.py with -I -B -S as root")
        _layout(INTAKE)
        _sealed(_lstat(INTAKE / "register.py"), 0o555, 0, 128 * 1024)
        parser = argparse.ArgumentParser(description="Nominate reviewed sales_handler bytes for offline evaluation only",
                                         allow_abbrev=False)
        parser.add_argument("--source-sha256", required=True)
        parser.add_argument("--candidate-sha256", required=True)
        parser.add_argument("--expect-current", required=True)
        parser.add_argument("--confirm-evaluation-only", required=True, action="store_true")
        opts = parser.parse_args()
        _require(not sys.stdin.isatty(), "provide exact reviewed bytes on stdin")
        raw = sys.stdin.buffer.read(MAX_SOURCE_BYTES + 1)
        os.umask(0o077)
        receipt = _register(raw, source=opts.source_sha256, candidate=opts.candidate_sha256, expect=opts.expect_current)
    except (OSError, NominationError) as exc:
        message = str(exc) if isinstance(exc, NominationError) else "cannot safely read or publish intake artifacts"
        print(f"nomination refused: {message}", file=sys.stderr)
        return 2
    print(_canonical(receipt).decode("ascii"), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())

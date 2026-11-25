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
argument. Do not run the working-tree copy as root. Static scope allows the
original pure guard edits or the separate fixed retry/remember hook ABI.
The latter cannot be combined with additional guard or scaffold edits.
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
from copy import deepcopy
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
_HOOKS = {"review_retry": ("args", "reserved", "units", "now"),
          "review_remember": ("args", "reserved", "response", "now")}
_HOOK_KEYS = _FIELDS | {"checkout_jwt", "replay", "response", "receipt", "reply", "state", "completed",
                        "units", "expires_at", "price", "item", "request", "quantity"}
_HOOK_BUILTINS = {"bool", "dict", "int", "isinstance", "len", "list", "range", "str", "tuple"}
_HOOK_TYPES = {"bool", "dict", "int", "list", "str", "tuple"}
_HOOK_SCAN = 64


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


def _guard_scope(baseline, candidate):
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


def _hook_spec(fn, name):
    a = fn.args
    _require(type(fn) is ast.FunctionDef and fn.name == name
             and [arg.arg for arg in a.args] == list(_HOOKS[name])
             and not (a.posonlyargs or a.vararg or a.kwonlyargs or a.kwarg or a.defaults
                      or fn.decorator_list or fn.returns or fn.type_comment or getattr(fn, "type_params", ()))
             and all(arg.annotation is None for arg in a.args), "invalid evaluation hook signature")


def _hook_language(fn, name):
    _hook_spec(fn, name)
    nodes = list(ast.walk(fn))
    _require(len(nodes) <= 400, "evaluation hook syntax limit")
    args = set(_HOOKS[name])
    stores = {n.id for n in nodes if type(n) is ast.Name and type(n.ctx) is ast.Store}
    _require(all(re.fullmatch(r"[a-zA-Z][a-zA-Z_0-9]{0,39}", k) for k in stores)
             and not stores & (args | _HOOK_BUILTINS | _HOOKS.keys()), "invalid evaluation hook binding")
    # Mutable scratch receivers must have precisely one binding: a fresh dict
    # literal/copy. Never mutate an aliased nested object through a scratch name.
    mutable = {"reserved"}
    for node in nodes:
        if (type(node) is ast.Assign and len(node.targets) == 1 and type(node.targets[0]) is ast.Name
                and sum(type(v) is ast.Name and type(v.ctx) is ast.Store and v.id == node.targets[0].id
                        for v in nodes) == 1
                and (type(node.value) is ast.Dict or type(node.value) is ast.Call
                     and type(node.value.func) is ast.Name and node.value.func.id == "dict")):
            mutable.add(node.targets[0].id)

    def mutation(node):
        _require(type(node) is ast.Name and node.id in mutable, "mutation needs a local reservation/dict receiver")

    def value(node, *, read_container=False, allow_items=False):
        kind = type(node)
        if kind is ast.Constant:
            v = node.value
            _require(v is None or type(v) is bool or type(v) is int and abs(v) <= 10**9
                     or type(v) is str and (not v or v in _HOOK_KEYS), "invalid hook literal")
        elif kind is ast.Name:
            _require(node.id in args | stores and type(node.ctx) is ast.Load, "nonlocal read in evaluation hook")
            _require(node.id not in mutable or read_container, "mutable hook container cannot escape by reference")
        elif kind in (ast.Tuple, ast.List):
            for child in node.elts:
                value(child)
        elif kind is ast.Dict:
            for key, child in zip(node.keys, node.values):
                value(key)  # None node here means dictionary unpacking, not the literal None
                value(child)
        elif kind is ast.Subscript:
            value(node.value, read_container=True)
            value(node.slice)
        elif kind is ast.Call:
            func = node.func
            _require(not node.keywords, "keyword forwarding in evaluation hook")
            if type(func) is ast.Name:
                bid, inputs = func.id, node.args
                _require(bid in _HOOK_BUILTINS - {"range"}, "unapproved call in evaluation hook")
                if bid == "isinstance":
                    _require(len(inputs) == 2 and type(inputs[1]) is ast.Name and inputs[1].id in _HOOK_TYPES,
                             "invalid hook type check")
                    value(inputs[0], read_container=True)
                else:
                    _require(len(inputs) in ((0, 1) if bid == "dict" else (1,)), "invalid pure builtin arity")
                    for item in inputs:
                        value(item, read_container=bid in {"bool", "dict", "len"},
                              allow_items=bid in {"list", "dict"})
            else:
                _require(type(func) is ast.Attribute and func.attr in {"get", "items", "pop"},
                         "unapproved method in evaluation hook")
                if func.attr == "pop":
                    mutation(func.value)
                if func.attr == "items":
                    _require(allow_items, "hook mapping view must be copied")
                _require(len(node.args) in ((0,) if func.attr == "items" else (1, 2)), "invalid hook method arity")
                value(func.value, read_container=True)
                for item in node.args:
                    value(item)
        elif kind is ast.BinOp:
            # No concatenation, multiplication or accumulating values in scans.
            _require(type(node.op) in (ast.Add, ast.Sub) and type(node.left) is ast.Name
                     and node.left.id == "now" and type(node.right) is ast.Constant
                     and type(node.right.value) is int and 0 <= node.right.value <= 10**6,
                     "only bounded time offsets are permitted in evaluation hooks")
        elif kind in _EXPR and kind is not ast.Load:
            for child in ast.iter_child_nodes(node):
                value(child)
        else:
            raise NominationError("invalid expression in evaluation hook")

    def target(node, unpack=False):
        if type(node) is ast.Name:
            _require(node.id in stores, "invalid local hook assignment")
        elif unpack and type(node) is ast.Tuple:
            _require(all(type(item) is ast.Name and item.id in stores for item in node.elts),
                     "invalid hook destructuring")
        else:
            _require(not unpack and type(node) is ast.Subscript, "invalid hook mutation")
            mutation(node.value)
            value(node.slice)

    def scan(node):
        # At most 64 iterations, with no nested scans. A list slice bounds
        # scanning units; dictionary scans use a single range and JSON lookups.
        if (type(node) is ast.Call and type(node.func) is ast.Name and node.func.id == "range"
                and not node.keywords and len(node.args) == 1):
            bound, = node.args
        else:
            _require(type(node) is ast.Subscript and type(node.slice) is ast.Slice
                     and node.slice.lower is None and node.slice.step is None, "unbounded hook scan")
            value(node.value)
            bound = node.slice.upper
        _require(type(bound) is ast.Constant and type(bound.value) is int and 0 <= bound.value <= _HOOK_SCAN,
                 "unbounded hook scan")

    def suite(body, in_scan=False):
        for stmt in body:
            kind = type(stmt)
            if kind is ast.Assign:
                _require(len(stmt.targets) == 1 and stmt.type_comment is None, "invalid hook assignment")
                target(stmt.targets[0])
                value(stmt.value)
            elif kind is ast.If:
                value(stmt.test)
                suite(stmt.body, in_scan)
                suite(stmt.orelse, in_scan)
            elif kind is ast.For:
                _require(not in_scan and not stmt.orelse and stmt.type_comment is None, "nested or extended hook scan")
                target(stmt.target, unpack=True)
                scan(stmt.iter)
                suite(stmt.body, True)
            elif kind is ast.Return:
                if stmt.value is not None:
                    value(stmt.value)
            elif kind is ast.Expr:
                value(stmt.value)
            elif kind not in (ast.Pass,) and not (in_scan and kind in (ast.Break, ast.Continue)):
                raise NominationError("invalid statement in evaluation hook")

    suite(fn.body)


def _result_return(node):
    if type(node) is not ast.Return or type(node.value) is not ast.Dict or len(node.value.keys) != 3:
        return False
    keys = node.value.keys
    if not all(type(k) is ast.Constant and type(k.value) is str for k in keys):
        return False
    values = {k.value: v for k, v in zip(keys, node.value.values)}
    return (values.keys() == {"reply", "data", "state"}
            and _same(values["reply"], ast.Name(id="reply", ctx=ast.Load()))
            and _same(values["data"], ast.Name(id="data", ctx=ast.Load()))
            and _same(values["state"], ast.Constant(value="completed")))


def _reservations_write(stmt):
    if (type(stmt) is not ast.Try or stmt.orelse or stmt.finalbody or len(stmt.handlers) != 1
            or len(stmt.body) != 1 or type(stmt.body[0]) is not ast.With):
        return False
    handler, = stmt.handlers
    if (handler.name is not None or not isinstance(handler.type, ast.Name) or handler.type.id != "Exception"
            or len(handler.body) != 1 or type(handler.body[0]) is not ast.Return):
        return False
    failure = handler.body[0].value
    if not (type(failure) is ast.Dict and len(failure.keys) == 2
            and all(type(k) is ast.Constant and type(k.value) is str
                    for k in failure.keys + failure.values)):
        return False
    fields = {k.value: v.value for k, v in zip(failure.keys, failure.values)}
    if not (fields.keys() == {"reply", "state"} and fields["state"] == "input_required"
            and 0 < len(fields["reply"]) <= 512):
        return False
    block = stmt.body[0]
    if len(block.items) != 1 or len(block.body) != 1 or type(block.body[0]) is not ast.Expr:
        return False
    item = block.items[0]
    call, dump = item.context_expr, block.body[0].value
    if not (type(call) is type(dump) is ast.Call and type(item.optional_vars) is ast.Name):
        return False
    if not (type(call.func) is ast.Name and call.func.id == "open" and len(call.args) == 2
            and _same(call.args[0], ast.Constant(value="reserved_units.json"))
            and _same(call.args[1], ast.Constant(value="w"))
            and all(k.arg == "encoding" and type(k.value) is ast.Constant for k in call.keywords)):
        return False
    handle = ast.Name(id=item.optional_vars.id, ctx=ast.Load())
    return (_same(dump.func, ast.Attribute(value=ast.Name(id="json", ctx=ast.Load()), attr="dump", ctx=ast.Load()))
            and len(dump.args) == 2 and _same(dump.args[0], ast.Name(id="reserved", ctx=ast.Load()))
            and _same(dump.args[1], handle)
            and all(k.arg in {"ensure_ascii", "sort_keys", "indent"} and type(k.value) is ast.Constant
                    for k in dump.keywords))


def _hook_scope(baseline, candidate):
    expected, proposed = _tree(baseline), _tree(candidate)
    run = _run(expected)
    _run(proposed)
    _require(not any(type(n) is ast.Name and n.id in ({"prior_response"} | _HOOKS.keys())
                     or isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.name in _HOOKS
                     for n in ast.walk(expected)), "v11 evaluation hook binding collision")
    helpers = proposed.body[-2:]
    _require(len(helpers) == 2 and all(type(h) is ast.FunctionDef for h in helpers), "missing final evaluation hooks")
    for helper, name in zip(helpers, _HOOKS):
        _hook_language(helper, name)
    ok = [s for s in run.body if type(s) is ast.FunctionDef and s.name == "ok"]
    writes = [s for s in ast.walk(run) if _reservations_write(s)]
    _require(len(ok) == len(writes) == 1, "v11 must have one ok marker and one reservations write")
    retry = ast.parse(
        "prior_response = review_retry(args, reserved, us, now)\n"
        "if isinstance(prior_response, dict):\n"
        "    return prior_response\n"
    ).body
    marker = run.body.index(ok[0])
    run.body[marker:marker] = retry
    returns = []

    def suites(node):
        # Consider the run body and its original ok helper, never another
        # nested function or class. Preserve the exact original reply dict AST.
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node not in (run, ok[0]):
            return
        for _, field in ast.iter_fields(node):
            if isinstance(field, list):
                for at, item in enumerate(field):
                    if _result_return(item):
                        returns.append((field, at, item.value))
                    elif isinstance(item, ast.AST):
                        suites(item)

    suites(run)
    _require(len(returns) == 1, "v11 must have one completed reply/data return")
    field, at, response = returns[0]
    remember = ast.parse("review_remember(args, reserved, None, now)").body[0]
    remember.value.args[2] = deepcopy(response)
    field[at:at] = [remember, deepcopy(writes[0])]
    _require(_same(expected, ast.Module(body=proposed.body[:-2], type_ignores=proposed.type_ignores)),
             "candidate changes the frozen v11 hook scaffold")


def _scope(baseline, candidate):
    # Leave the prior guard ABI unchanged. Recognize the separate hook ABI
    # only through its reserved top-level names, never mixed with guard edits.
    tree = _tree(candidate)
    if any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in _HOOKS for node in tree.body):
        _hook_scope(baseline, candidate)
    else:
        _guard_scope(baseline, candidate)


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

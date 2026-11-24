"""Validate Code Desk drafts and adapt the shared forge without changing live calls."""

import ast
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import threading

from codedesk_sandbox import SandboxUnavailable


SOURCE_LIMIT = 16384
TOOL_FILES = ("permission.yml", "logic.py", "test.py", "forge.json")
SENSITIVE = re.compile(
    r"-----BEGIN |(?:Bearer\s+|https?://[^/\s]+:)[A-Za-z0-9_./+=-]{8,}|"
    r"(?:gh[pousr]_|github_pat_|sk-(?:proj-|or-v1-)?)[A-Za-z0-9_-]{12,}|"
    r"\beyJ[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{12,}\.|"
    r"(?:api[_-]?key|access[_-]?token|private[_-]?key|password|secret|token)"
    r"""["']?\s*[:=]\s*["'][^"'\r\n]{8,}""", re.I,
)


class Rejected(ValueError):
    pass


class Stale(Rejected):
    pass


class RecoveryRequired(Rejected):
    pass


class PromotionRecordPending(RuntimeError):
    """Files might have been installed, but final journal state is not confirmed."""


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def path_stat(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise Rejected("symbolic links and reparse points are not allowed")
    return info


def dir_check(path, required=True):
    info = path_stat(path)
    if (info is None and required) or (info is not None and not stat.S_ISDIR(info.st_mode)):
        raise Rejected("expected a regular directory")
    return info is not None


def exact_entries(path, files):
    dir_check(path)
    if {entry.name for entry in path.iterdir()} != set(files):
        raise Stale("tool directory does not have exactly the expected files")


def read_bytes(path, limit=SOURCE_LIMIT):
    info = path_stat(path)
    if info is None or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > limit:
        raise Rejected("expected a small regular file (no hard links)")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise Rejected("file exceeded the size limit")
    return data


def validate_name(kit, name):
    if (not isinstance(name, str) or not kit.NAME.fullmatch(name) or name in kit.FIXED
            or re.fullmatch(r"con|prn|aux|nul|com[1-9]|lpt[1-9]", name)):
        raise Rejected("invalid or reserved tool name")
    return name


def check_code(source, entry, parameters):
    if not isinstance(source, str) or not 0 < len(source.encode("utf-8")) <= SOURCE_LIMIT:
        raise Rejected("source is missing or too large")
    if re.search(r"[\x00-\x08\x0b-\x1f\x7f\u202a-\u202e\u2066-\u2069]", source):
        raise Rejected("source contains unsafe controls or non-LF line endings")
    try:
        tree = ast.parse(source)
        compile(tree, "<draft>", "exec")
    except (SyntaxError, ValueError, RecursionError):
        raise Rejected(f"invalid Python: {entry}") from None
    defs = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == entry]
    if len(defs) != 1 or not isinstance(defs[0], ast.FunctionDef):
        raise Rejected(f"expected one top-level def {entry}")
    fn = defs[0]
    sig = fn.args
    if ([p.arg for p in sig.posonlyargs + sig.args] != parameters
            or sig.kwonlyargs or sig.vararg or sig.kwarg or fn.decorator_list
            or any(isinstance(n, (ast.Yield, ast.YieldFrom)) for n in ast.walk(fn))):
        raise Rejected(f"invalid {entry} signature or decorator")
    if entry == "test" and not any(isinstance(n, (ast.Assert, ast.Raise)) for n in ast.walk(fn)):
        raise Rejected("test must contain assertions or explicit checks that raise")
    # A conservative preflight, not a substitute for OS isolation or human review.
    dangerous = {"ctypes", "_ctypes", "subprocess", "multiprocessing", "pty", "resource",
                 "posix", "signal", "importlib", "sys", "builtins", "inspect", "marshal", "pickle"}
    execution = {"exec", "eval", "compile", "__import__", "_exit", "system", "popen", "fork", "forkpty",
                 "posix_spawn", "posix_spawnp", "spawn", "getattr", "setattr", "delattr", "globals", "locals", "vars"}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.level or (node.module or "").split(".")[0] in dangerous):
            raise Rejected("dynamic/native/process access is not permitted")
        if isinstance(node, (ast.Import, ast.ImportFrom)) and any(
                alias.name.split(".")[0] in dangerous | execution for alias in node.names):
            raise Rejected("dynamic/native/process access is not permitted")
        symbol = node.attr if isinstance(node, ast.Attribute) else node.id if isinstance(node, ast.Name) else ""
        if symbol in execution or symbol.startswith(("exec", "spawn")) or isinstance(node, ast.Attribute) and symbol.startswith("_"):
            raise Rejected("dynamic/native/process access is not permitted")


def check_candidate(kit, name, value):
    if not isinstance(value, dict) or set(value) != {"name", "description", "permission", "logic", "test"}:
        raise Rejected("model must return exactly the forge_tool argument object")
    if validate_name(kit, value["name"]) != name:
        raise Rejected("draft changed the tool name")
    description = value["description"]
    if not isinstance(description, str) or not description.strip() or len(description) > 600:
        raise Rejected("invalid tool description")
    perm = value["permission"]
    lists = {"identity": {"shop", "buyer"}, "wallet": {"sign", "sign_jwt", "pay"}, "handles": {"a2a"}}
    if not isinstance(perm, dict) or set(perm) - (set(lists) | {"network", "write", "pay_limit", "timeout"}):
        raise Rejected("unknown permission or exec requested (always denied)")
    for field in set(lists) | {"network", "write"}:
        items = perm.get(field, [])
        if not isinstance(items, list) or len(items) > 12 or any(
                not isinstance(item, str) or not 1 <= len(item) <= 120 for item in items):
            raise Rejected(f"invalid permission list: {field}")
        for item in items:
            if field in lists and item not in lists[field]:
                raise Rejected(f"invalid permission: {field}")
            if field == "network" and not re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9.-]*[a-zA-Z0-9])?", item):
                raise Rejected("network entries must be hostnames")
            if field == "write":
                parts = item.split("/")
                if (parts[0].lower() in {"tools", "app", "bridge", "logs", "agent.json", "meshkit.json"} or any(
                        not re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]*", p)
                        or p.lower().endswith((".key", ".pem", ".env")) or p.endswith(".")
                        or re.fullmatch(r"(?i:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?", p) for p in parts)):
                    raise Rejected("unsafe declared write path")
    for key, low, high in (("timeout", 5, 180), ("pay_limit", 0, 10**12)):
        if key in perm and (type(perm[key]) is not int or not low <= perm[key] <= high):
            raise Rejected(f"invalid {key}")
    if "pay" in perm.get("wallet", []) and not perm.get("pay_limit"):
        raise Rejected("wallet.pay requires an explicit positive pay_limit")
    check_code(value["logic"], "run", ["args", "kit"])
    check_code(value["test"], "test", ["run", "kit"])
    return value


def toolbox_class(kit):
    class DeskToolbox(kit.Toolbox):
        def __init__(self, root, ctx):
            self._desk = threading.local()
            self.quarantined = set()
            self.recovery_all = False
            dir_check(root)
            dir_check(root / "tools", required=False)
            index = path_stat(root / "tools" / "index.json")
            if index is not None and (not stat.S_ISREG(index.st_mode) or index.st_nlink != 1):
                raise Rejected("unexpected shared tool index path")
            self._prime_recovery(root)
            super().__init__(root, ctx)
            self.lock = threading.RLock()

        def load(self):
            # The shared loader follows symlinks before hashing them. Read only
            # regular, matching files here, including while restoring a pending forge.
            for directory in sorted(self.dir.iterdir()):
                if not kit.NAME.fullmatch(directory.name):
                    continue
                try:
                    if not dir_check(directory, required=False):
                        continue
                    disk = self._read_install(directory, directory.name)
                    meta = kit.forge_runner.parse_permission(disk["source"]["permission.yml"])
                    self.tools[directory.name] = {"description": meta.get("description", ""),
                                                  "perm": meta.get("permission") or {},
                                                  "version": disk["version"], "dir": directory}
                except (OSError, ValueError, KeyError, TypeError):
                    kit.log(f"[forge] {directory.name}: skipped (invalid tool path or metadata)")

        def _prime_recovery(self, root):
            # The public agent starts before the miniapp restores its queue. Block
            # ambiguous installs before any live call can observe them.
            path = root
            try:
                for part in (".kit", "codedesk", "jobs"):
                    path /= part
                    if not dir_check(path, required=False):
                        return
                for job in path.iterdir():
                    if not re.fullmatch(r"[0-9a-f]{32}", job.name):
                        continue
                    dir_check(job)
                    events = job / "events.jsonl"
                    if path_stat(events) is None:
                        continue
                    records = read_bytes(events, 32768).splitlines()
                    if records and (json.loads(records[-1])["state"] in {"applying", "recovery_required"}
                                    or any(path_stat(job / marker) is not None
                                           for marker in ("completion-pending", "recovery-pending"))):
                        req = json.loads(read_bytes(job / "request.json", 50000))
                        self.quarantined.add(validate_name(kit, req["tool"]))
            except (OSError, ValueError, AttributeError, TypeError, KeyError):
                self.recovery_all = True

        def _require_clear(self, name):
            if self.recovery_all or name in self.quarantined:
                raise RecoveryRequired("tool is locked for operator recovery")

        def _read_install(self, directory, name):
            if not dir_check(directory, required=False):
                return {"sha": None, "source": {}, "version": 0, "hashes": {}}
            exact_entries(directory, TOOL_FILES)
            blobs = {f: read_bytes(directory / f, SOURCE_LIMIT * 2) for f in TOOL_FILES}
            hashes = {f: digest(data) for f, data in blobs.items()}
            record = json.loads(blobs["forge.json"])
            if (not isinstance(record, dict) or record.get("tool") != name
                    or type(record.get("version")) is not int or record["version"] < 1
                    or record.get("sha256") != {f: hashes[f] for f in TOOL_FILES[:-1]}):
                raise Stale("forge metadata does not match the tool")
            source = {f: blobs[f].decode("utf-8") for f in TOOL_FILES[:-1]}
            return {"sha": digest(canonical(hashes)), "source": source, "version": record["version"],
                    "hashes": {f: hashes[f] for f in TOOL_FILES[:-1]}}

        def snapshot(self, name):
            validate_name(kit, name)
            with self.lock:
                dir_check(self.root)
                dir_check(self.dir)
                directory = self.dir / name
                current = self.tools.get(name)
                disk = self._read_install(directory, name)
                if not disk["version"]:
                    if current is not None:
                        raise Stale("registered tool is missing")
                elif current is None or current.get("dir") != directory or current.get("version") != disk["version"]:
                    raise Stale("registered tool does not match disk")
                return disk

        def forge(self, args):
            with self.lock:
                context = getattr(self._desk, "approval", None)
                if context is None or args is not context[0]:
                    return {"test": "denied", "error": "Tool creation and updates require Code Desk testing and owner approval."}
                return super().forge(args)

        def call(self, name, args):
            with self.lock:  # covers permissions, subprocess lifetime, and shared stats/index writes
                if self.recovery_all or name in self.quarantined:
                    return {"ok": False, "error": "tool is locked for operator recovery"}
                return super().call(name, args)

        def read(self, name):
            with self.lock:
                if self.recovery_all or name in self.quarantined:
                    return "error: tool is locked for operator recovery"
                if name in self.tools:
                    try:
                        self.snapshot(name)
                    except (OSError, ValueError):
                        return "error: tool files no longer match trusted metadata"
                return super().read(name)

        def run(self, name, mode, args=None, d=None):
            with self.lock:
                context = getattr(self._desk, "approval", None)
                if context is None:
                    if self.recovery_all or name in self.quarantined:
                        return {"ok": False, "error": "tool is locked for operator recovery"}
                    if mode != "call":
                        return {"ok": False, "error": "tool tests require approved Code Desk isolation"}
                    try:
                        self.snapshot(name)
                        if name not in self.tools or (d is not None and d != self.tools[name]["dir"]):
                            raise Rejected("not a registered tool")
                    except (OSError, ValueError):
                        return {"ok": False, "error": "tool files no longer match trusted metadata"}
                    return super().run(name, mode, args, d)
                return self._promotion_test(name, mode, d, context)

        def _promotion_test(self, name, mode, d, context):
            candidate, sandbox, plan, evidence = context
            if mode != "test" or name != candidate["name"] or d != self.dir / f".new-{name}":
                raise Rejected("unexpected forge test invocation")

            def check_staging():
                exact_entries(d, TOOL_FILES[:-1])
                if {f: digest(read_bytes(d / f, SOURCE_LIMIT * 2)) for f in TOOL_FILES[:-1]} != plan["expected"]:
                    raise Stale("staged files differ from the approved candidate")

            try:
                check_staging()
                out = sandbox.verify(candidate)
                if (self.snapshot(name)["sha"] != plan["base_sha"]
                        or digest(canonical(candidate)) != plan["candidate_sha"]):
                    raise Stale("base tool changed during isolated testing")
                self._promotion_paths(name, plan["base_version"], staging=True)
                check_staging()
            except SandboxUnavailable as exc:
                out = {"ok": False, "blocked": True, "error": str(exc)}
            except (Rejected, ValueError, OSError):
                out = {"ok": False, "stale": True, "error": "staged or base files no longer match approval"}
            evidence(out)
            return out

        def _expected(self, candidate, version):
            name = candidate["name"]
            return {"logic.py": candidate["logic"].replace("\r\n", "\n"),
                    "test.py": candidate["test"].replace("\r\n", "\n"),
                    "permission.yml": kit.write_permission(
                        name, candidate["description"], candidate["permission"], version,
                        f"{name}@{version - 1}" if version > 1 else None)}

        def plan(self, candidate, base):
            return {"base_sha": base["sha"], "base_version": base["version"],
                    "candidate_sha": digest(canonical(candidate)),
                    "expected": {f: digest(text.replace("\n", os.linesep).encode("utf-8"))
                                 for f, text in self._expected(candidate, base["version"] + 1).items()}}

        def _promotion_paths(self, name, base_version, staging=False):
            if not staging and path_stat(self.dir / f".new-{name}") is not None:
                raise Stale("an abandoned forge staging path needs operator inspection")
            deprecated = self.dir / ".deprecated"
            if dir_check(deprecated, required=False) and base_version:
                if path_stat(deprecated / f"{name}@{base_version}") is not None:
                    raise Stale("expected retirement path already exists")
            dir_check(self.root / "logs")
            log_info = path_stat(self.root / "logs" / "forge.jsonl")
            if log_info is not None and (not stat.S_ISREG(log_info.st_mode) or log_info.st_nlink != 1):
                raise Rejected("unexpected shared forge log path")

        def reconcile(self, name, plan):
            """Read-only reconciliation: never move or retry tools based on a partial transaction."""
            with self.lock:
                try:
                    validate_name(kit, name)
                    if (set(plan) != {"base_sha", "base_version", "candidate_sha", "expected"}
                            or type(plan["base_version"]) is not int or plan["base_version"] < 0
                            or set(plan["expected"]) != set(TOOL_FILES[:-1])):
                        raise Stale("missing approval evidence")
                    current = self.snapshot(name)
                    version = plan["base_version"]
                    retired = self.dir / ".deprecated" / f"{name}@{version}"
                    archive = dir_check(retired.parent, required=False) and path_stat(retired) is not None
                    if path_stat(self.dir / f".new-{name}") is not None:
                        raise Stale("staging remains")
                    if (current["version"] == version and current["sha"] == plan["base_sha"] and not archive):
                        return {"outcome": "unchanged"}
                    base_ok = (version == 0 and plan["base_sha"] is None and not archive
                               or version > 0 and archive and self._read_install(retired, name)["sha"] == plan["base_sha"])
                    if current["version"] == version + 1 and current["hashes"] == plan["expected"] and base_ok:
                        return {"outcome": "installed", "version": current["version"], "installed_sha": current["sha"]}
                except (OSError, Rejected, TypeError, KeyError, ValueError):
                    pass
                return {"outcome": "ambiguous"}

        def approved_forge(self, candidate, plan, sandbox, evidence, started, completed, needs_recovery):
            name = validate_name(kit, candidate["name"])
            check_candidate(kit, name, candidate)
            with self.lock:
                self._require_clear(name)
                current = self.snapshot(name)
                if self.plan(candidate, current) != plan:
                    raise Stale("base tool or draft changed since review")
                for filename in candidate["permission"].get("write", []):
                    target = self.root
                    parts = filename.split("/")
                    for part in parts[:-1]:
                        target /= part
                        if not dir_check(target, required=False):
                            break
                    else:
                        info = path_stat(target / parts[-1])
                        if info is not None and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
                            raise Rejected("declared write target already exists and is not a regular file")
                self._promotion_paths(name, current["version"])
                version = current["version"] + 1
                started()
                checked = {}

                def record_test(result):
                    evidence(result)
                    checked.update(result)

                self._desk.approval = (candidate, sandbox, plan, record_test)
                try:
                    result = self.forge(candidate)
                except Exception:
                    result = None
                finally:
                    del self._desk.approval
                observed = self.reconcile(name, plan)
                success = (isinstance(result, dict) and result.get("test") == "passed"
                           and result.get("tool") == name and result.get("version") == version)
                if (success and checked.get("ok") is True and observed["outcome"] == "installed"
                        and digest(canonical(candidate)) == plan["candidate_sha"]):
                    promotion = {k: observed[k] for k in ("version", "installed_sha")}
                    try:
                        completed(promotion)
                    except Exception:
                        self.quarantined.add(name)
                        raise PromotionRecordPending from None
                    return
                if isinstance(result, dict) and result.get("test") == "failed" and observed["outcome"] == "unchanged":
                    return None
                if result is None and observed["outcome"] == "unchanged":
                    return None
                self.quarantined.add(name)
                try:
                    needs_recovery(observed)
                except Exception:
                    raise PromotionRecordPending from None
                return None

    return DeskToolbox

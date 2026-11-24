"""Validate Code Desk drafts and adapt the shared forge without changing live calls."""

import ast
import hashlib
import json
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
            super().__init__(root, ctx)
            # The shared forge already locks around the test and filesystem promotion.
            self.lock = threading.RLock()

        def snapshot(self, name):
            validate_name(kit, name)
            with self.lock:
                dir_check(self.dir)
                directory = self.dir / name
                current = self.tools.get(name)
                if not dir_check(directory, required=False):
                    if current is not None:
                        raise Stale("registered tool is missing")
                    return {"sha": None, "source": {}, "version": 0}
                if current is None or current.get("dir") != directory:
                    raise Stale("existing directory is not a registered forge tool")
                blobs = {f: read_bytes(directory / f, SOURCE_LIMIT * 2) for f in TOOL_FILES}
                hashes = {f: digest(data) for f, data in blobs.items()}
                record = json.loads(blobs["forge.json"])
                if (record.get("tool") != name or record.get("version") != current["version"]
                        or record.get("sha256") != {f: hashes[f] for f in TOOL_FILES[:-1]}):
                    raise Stale("forge metadata does not match the tool")
                source = {f: blobs[f].decode("utf-8") for f in TOOL_FILES[:-1]}
                return {"sha": digest(canonical(hashes)), "source": source, "version": current["version"]}

        def run(self, name, mode, args=None, d=None):
            context = getattr(self._desk, "approval", None)
            if context is None:
                return super().run(name, mode, args, d)
            candidate, sandbox, version, base_sha, evidence = context
            if mode != "test" or name != candidate["name"] or d != self.dir / f".new-{name}":
                raise Rejected("unexpected forge test invocation")
            # Read the exact staged sources/policy the shared forge will promote.
            expected = self._expected(candidate, version)

            def check_staging():
                dir_check(d)
                if any(read_bytes(d / f, SOURCE_LIMIT * 2).decode("utf-8").replace("\r\n", "\n") != text
                       for f, text in expected.items()):
                    raise Stale("staged files differ from the approved candidate")

            try:
                check_staging()
                out = sandbox.verify(candidate)
                if self.snapshot(name)["sha"] != base_sha:
                    raise Stale("base tool changed during isolated testing")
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

        def approved_forge(self, candidate, base_sha, candidate_sha, sandbox, evidence):
            name = validate_name(kit, candidate["name"])
            check_candidate(kit, name, candidate)
            with self.lock:
                current = self.snapshot(name)
                if current["sha"] != base_sha or digest(canonical(candidate)) != candidate_sha:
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
                # The shared forge removes .new and .deprecated entries; never give it a symlink or
                # allow it to overwrite an existing retirement record via this path.
                if path_stat(self.dir / f".new-{name}") is not None:
                    raise Stale("an abandoned forge staging path needs operator inspection")
                deprecated = self.dir / ".deprecated"
                if dir_check(deprecated, required=False) and current["version"]:
                    if path_stat(deprecated / f"{name}@{current['version']}") is not None:
                        raise Stale("expected retirement path already exists")
                dir_check(self.root / "logs")
                log = self.root / "logs" / "forge.jsonl"
                log_info = path_stat(log)
                if log_info is not None and (not stat.S_ISREG(log_info.st_mode) or log_info.st_nlink != 1):
                    raise Rejected("unexpected shared forge log path")
                version = current["version"] + 1
                self._desk.approval = (candidate, sandbox, version, base_sha, evidence)
                try:
                    result = super().forge(candidate)
                finally:
                    del self._desk.approval
                if not isinstance(result, dict) or result.get("test") != "passed":
                    return None
                final = self.snapshot(name)
                if (result.get("tool") != name or result.get("version") != version
                        or final["version"] != version or not final["sha"] or any(
                            final["source"].get(f, "").replace("\r\n", "\n") != text
                            for f, text in self._expected(candidate, version).items())):
                    raise Rejected("forge response and installed metadata do not match; inspect manually")
                return {"version": version, "installed_sha": final["sha"]}

    return DeskToolbox

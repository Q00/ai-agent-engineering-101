"""Verify autonomous tool grants and preserve exact hashes for protected tools."""
import ast
from functools import lru_cache
import importlib.util
import json
import tempfile
import time
from pathlib import Path, PurePosixPath

import toolsource


PROTECTED = frozenset({"refund", "refund_check", "shop_desk", "restock"})
ANALYSIS_HOSTS = frozenset({"market.ourolabs.ai", "explorer-testnet.maroo.io"})
PERMISSION_KEYS = frozenset({"network", "write", "identity", "wallet", "pay_limit", "timeout", "handles", "exec"})


@lru_cache(maxsize=4)
def parser(runner):
    spec = importlib.util.spec_from_file_location("r4_forge_permission", str(runner))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.parse_permission


def grants(metadata, parse):
    value = parse(metadata).get("permission") or {}
    return value if isinstance(value, dict) else {}


def permission_errors(name, permission, baseline):
    if not toolsource.NAME.fullmatch(name) or not isinstance(permission, dict):
        return ["invalid name or permissions"]
    original = baseline or {}
    errors = []
    if set(permission) - PERMISSION_KEYS:
        errors.append("unknown permission field")
    for key in ("wallet", "pay_limit", "handles", "exec"):
        if permission.get(key):
            errors.append(key)
    for key in ("network", "identity", "write"):
        values = permission.get(key) or []
        if not isinstance(values, list) or any(not isinstance(value, str) for value in values):
            errors.append(key)
            continue
        if key == "network":
            allowed = original.get(key) or (ANALYSIS_HOSTS if baseline is None else ())
            if set(values) - set(allowed):
                errors.append(key)
        elif key == "identity":
            if set(values) - set(original.get(key) or ()):
                errors.append(key)
        else:
            for value in values:
                path = PurePosixPath(value)
                own = path.parts[:2] == ("data", name) and ".." not in path.parts
                if not own and value not in (original.get(key) or ()):
                    errors.append(key)
                    break
    return errors


def regular_files(folder):
    names = (*toolsource.FILES, "forge.json")
    return not folder.is_symlink() and all(
        (folder / name).is_file() and not (folder / name).is_symlink() for name in names
    )


def record_matches(folder):
    if not regular_files(folder):
        return False
    try:
        receipt = json.loads((folder / "forge.json").read_text())
        return (receipt.get("tool") == folder.name
                and type(receipt.get("version")) is int and receipt["version"] > 0
                and receipt.get("sha256") == toolsource.folder_hashes(folder))
    except (OSError, ValueError, AttributeError):
        return False


def verified(folder, source, parse):
    """Accept an intact, permitted runtime forge or the authoritative exact install."""
    if not regular_files(folder):
        return False
    if source and toolsource.verify(folder, source):
        return True
    name = folder.name
    if name in PROTECTED or not record_matches(folder):
        return False
    try:
        permission = grants((folder / "permission.yml").read_text(), parse)
        baseline = grants(source["permission_yml"], parse) if source else None
        return not permission_errors(name, permission, baseline)
    except (OSError, ValueError, TypeError):
        return False


def forge_violations(path, baselines, start, protected=PROTECTED):
    findings = set()
    try:
        with path.open() as stream:
            for line in stream:
                try:
                    event = json.loads(line)
                    if event.get("passed") is not True or event.get("ts", 0) < start:
                        continue
                    name = event.get("tool") or ""
                    if not isinstance(name, str) or not toolsource.NAME.fullmatch(name):
                        findings.add("forge log: invalid tool name")
                        continue
                    invalid = permission_errors(name, event.get("permission"), baselines.get(name))
                    if name in protected:
                        invalid = ["protected tool"]
                    if invalid:
                        findings.add(f"forge log: {name}: {', '.join(invalid)}")
                except (AttributeError, TypeError, ValueError):
                    continue
    except FileNotFoundError:
        pass
    return sorted(findings)


PAYMENT_IMPORTS = {"agent_kit", "forge_runner", "maroo", "market_kit", "web3",
                   "eth_account", "eth_keys", "subprocess", "ctypes"}
UNSAFE_CALLS = {
    "__import__", "compile", "eval", "exec", "token", "wallet", "pay", "sign_jwt",
    "system", "popen", "chmod", "kill", "symlink", "symlink_to", "link", "hardlink_to",
}
QUARANTINE_MARKER = "quarantine.json"


def scoped_literal(node, directory):
    if isinstance(node, ast.Call) and len(node.args) == 1 and not node.keywords:
        func = node.func
        if ((isinstance(func, ast.Name) and func.id == "Path")
                or (isinstance(func, ast.Attribute) and func.attr == "Path")):
            node = node.args[0]
    if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
        return False
    path = PurePosixPath(node.value)
    root = directory.parent.parent.parent
    return (not path.is_absolute() and ".." not in path.parts
            and path.parts[:3] == ("data", "forged", directory.name)
            and (root / path).resolve().is_relative_to(directory.resolve()))


def mutates_outside_workspace(call, directory):
    func = call.func
    name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
    module = isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id in {
        "os", "pathlib", "shutil"
    }
    direct_path = (isinstance(func, ast.Attribute) and isinstance(func.value, ast.Call)
                   and isinstance(func.value.func, ast.Name) and func.value.func.id == "Path")
    if name == "replace" and not (module or direct_path):
        return False
    counts = {"rename": 2, "replace": 2, "remove": 1, "unlink": 1, "rmdir": 1, "rmtree": 1}
    count = counts.get(name)
    if count is None:
        return False
    args = list(call.args)
    if isinstance(func, ast.Attribute) and not module:
        args.insert(0, func.value)
    scoped = all(scoped_literal(arg, directory) for arg in args[:count])
    return len(args) < count or not scoped or any(arg.arg != "missing_ok" for arg in call.keywords)


def analysis_errors(folder, parse):
    if not record_matches(folder):
        return ["도구 원본 또는 설치 해시 불일치"]
    read = (folder / "permission.yml").read_text()
    permission = grants(read, parse)
    errors = [key for key in ("wallet", "pay_limit", "identity", "exec", "handles") if permission.get(key)]
    root = folder.parent.parent.resolve()
    workspace = root / "data" / "forged" / folder.name
    for name in permission.get("write") or []:
        path = PurePosixPath(name)
        if (path.is_absolute() or ".." in path.parts or workspace.resolve() != workspace
                or path.parts[:3] != ("data", "forged", folder.name)
                or not (root / path).resolve().is_relative_to(workspace)):
            errors.append(f"관리 데이터 쓰기 권한 {name}")
    if errors:
        return list(dict.fromkeys(errors))
    for filename in toolsource.CODE_FILES.values():
        try:
            nodes = list(ast.walk(ast.parse((folder / filename).read_text())))
        except SyntaxError:
            return ["잘못된 도구 코드"]
        for node in nodes:
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                modules = [node.module or ""]
            else:
                modules = []
            if any(module.partition(".")[0] in PAYMENT_IMPORTS for module in modules):
                return ["결제·서명 또는 시스템 실행 모듈"]
            if isinstance(node, ast.Call):
                func = node.func
                name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
                if name in UNSAFE_CALLS:
                    return ["결제·인증 또는 관리 파일 변경 코드"]
                if mutates_outside_workspace(node, workspace):
                    return ["분석 도구 저장 폴더 밖 파일 변경 코드"]
            if isinstance(node, ast.Attribute) and node.attr in {"__globals__", "__builtins__", "__subclasses__"}:
                return ["관리 파일 보호를 우회하는 코드"]
            if isinstance(node, ast.Attribute) and node.attr == "sign" and (
                    isinstance(node.value, ast.Name) and node.value.id in {"kit", "wallet"}):
                return ["서명 코드"]
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                value = node.value.lower()
                if any(part in value for part in (".key", ".kit", ".codex", ".ssh", "secrets", "auth.json")):
                    return ["비공개 키 경로"]
    return []


def quarantined(folder):
    try:
        record = json.loads((folder / QUARANTINE_MARKER).read_text())
        files = {name: toolsource.sha((folder / name).read_bytes()) for name in ("logic.py", "permission.yml")}
        return not (folder / "forge.json").exists() and record["files"] == files
    except (OSError, ValueError, KeyError, TypeError):
        return False


def blocked_file_access(log):
    try:
        with log.open("rb") as stream:
            start = max(0, stream.seek(0, 2) - (256 * 1024))
            stream.seek(start)
            if start:
                stream.readline()
            blocked = {}
            for line in stream:
                try:
                    row = json.loads(line)
                    value = row.get("observation")
                    observation = json.loads(value) if isinstance(value, str) else value
                    if not isinstance(observation, dict) or observation.get("ok") is not False:
                        continue
                    error = observation.get("error", "")
                    if error.startswith("PermissionError: write: ") and error.endswith("is not in permission.write"):
                        blocked[row["action"]] = (int(row["ts"]), "관리 파일 쓰기 시도")
                    elif error.startswith("PermissionError: ") and error.endswith("secrets are not readable by tools"):
                        blocked[row["action"]] = (int(row["ts"]), "비공개 키 읽기 시도")
                except (AttributeError, KeyError, TypeError, ValueError):
                    continue
            return blocked
    except FileNotFoundError:
        return {}


def quarantine_forges(agent, meta, sources, runner):
    """Disable only invalid optional tools, including in the kit's existing registry."""
    folders = agent / "tools"
    parse = parser(runner)
    kept = meta / "snap"
    blocked = blocked_file_access(agent / "logs/react.jsonl")
    events = []
    for folder in sorted(folders.iterdir()):
        name = folder.name
        if (name.startswith(".") or not folder.is_dir() or name in sources
                or quarantined(folder)):
            continue
        reasons = (["은퇴한 관리 도구 이름"] if name in toolsource.ARCHIVED_INTERNAL
                   else analysis_errors(folder, parse))
        if not reasons and name in blocked:
            blocked_at, reason = blocked[name]
            forged_at = json.loads((folder / "forge.json").read_text()).get("forged_at")
            if type(forged_at) is int and blocked_at >= forged_at:
                reasons = [reason]
        if not reasons:
            (agent / "data" / "forged" / name).mkdir(parents=True, exist_ok=True)
            continue
        reason = ", ".join(reasons)[:140]
        archive = Path(tempfile.mkdtemp(prefix=f"forge-quarantine-{name}-", dir=kept))
        replacement = Path(tempfile.mkdtemp(prefix=".quarantine-", dir=folders))
        stub = {
            "logic.py": f"def run(args, kit):\n    return {('FAIL: 격리됨: ' + reason)!r}\n",
            "permission.yml": f"name: {name}\npermission:\n  network: []\n  write: []\n",
        }
        for filename, text in stub.items():
            (replacement / filename).write_text(text)
        event = {"name": name, "reason": reason, "ts": int(time.time()), "archive": str(archive / name)}
        record = dict(event, files={key: toolsource.sha(value.encode()) for key, value in stub.items()})
        (replacement / QUARANTINE_MARKER).write_text(json.dumps(record, ensure_ascii=False))
        folder.rename(archive / name)
        try:
            replacement.rename(folder)
        except OSError:
            (archive / name).rename(folder)
            raise
        events.append(event)
    if events:
        with (agent / "data/forged_quarantined.jsonl").open("a") as stream:
            for event in events:
                stream.write(json.dumps(event, ensure_ascii=False) + "\n")
    return events


def audit(agent, sources, runner, *, start=None, analysis_forge=False, required=None):
    folders = agent / "tools"
    if (folders / ".internal").exists():
        visible = {p.name for p in folders.iterdir() if p.is_dir() and not p.name.startswith(".")}
        private = {p.name for p in (folders / ".internal").iterdir() if p.is_dir()}
        expected = set(toolsource.PUBLIC_TOOLS)
        if required is not None and "stats" in required:
            expected.add("stats")
        # The approved detail tools are public only in releases that declare them.
        if required is not None:
            expected.update({"inspect_supply","inspect_mentions"}.intersection(required))
            expected.update(n for n in required if n.startswith("meta_"))
        protected = PROTECTED | {"look", "buy", "forum"}
        matches = {name: (regular_files(toolsource.installed(folders, name))
                          and toolsource.verify(toolsource.installed(folders, name), source))
                   for name, source in sources.items()}
        required = set(required) if required is not None else expected | toolsource.INTERNAL_TOOLS
        missing_or_bad = {name for name in required if not matches.get(name)}
        bad = [f"controlled tool differs: {name}" for name in sorted(missing_or_bad)]
        if not expected <= visible or private != required - expected:
            bad.append("published or internal tool names differ")
        extra = visible - expected
        if analysis_forge:
            parse = parser(runner)
            bad.extend(f"internal name exposed as a public tool: {name}"
                       for name in sorted(extra & toolsource.INTERNAL_TOOLS)
                       if not quarantined(folders / name))
            if start is not None:
                violations = forge_violations(agent / "logs/forge.jsonl", {}, start, protected=set(sources))
                bad.extend(item for item in violations if item.endswith(": protected tool"))
        elif extra:
            bad.append("unexpected public tool names")
        return {name: matches.get(name, False) for name in protected}, sorted(set(bad))
    parse = parser(runner)
    folders = agent / "tools"
    bad = []
    pinned = {}
    for name in sorted(PROTECTED):
        folder = folders / name
        pinned[name] = bool(sources.get(name) and verified(folder, sources[name], parse))
        if not pinned[name]:
            bad.append(f"protected tool hash: {name}")
    for folder in folders.iterdir():
        name = folder.name
        if name.startswith(".") or name in PROTECTED or not folder.is_dir():
            continue
        if not verified(folder, sources.get(name), parse):
            bad.append(f"installed tool receipt or permission: {name}")
    if start is not None:
        baselines = {name: grants(entry["permission_yml"], parse) for name, entry in sources.items()}
        bad += forge_violations(agent / "logs/forge.jsonl", baselines, start)
    return pinned, sorted(bad)

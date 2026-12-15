"""Bind the original SDK to one classroom model and the pinned demand recorder."""

from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha1, sha256
import io
import json
from math import isfinite
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
from time import time

MARKET = "https://market.ourolabs.ai"
SHOP = "outseop-r4"
TOOL = "customer_demand"
DATABASE = "state/r4-demand/customer-demand.sqlite3"
FILES = {"logic.py", "test.py", "permission.yml", "forge.json"}
HEX = re.compile(r"[a-f0-9]{64}\Z")


def _read(path, maximum=2 * 1024 * 1024, *, private=False):
    path = Path(path)
    if path.resolve(strict=True) != path:
        raise ValueError("noncanonical demand adapter path")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as file:
        before = os.fstat(file.fileno())
        mode = stat.S_IMODE(before.st_mode)
        if (not stat.S_ISREG(before.st_mode) or before.st_uid != os.getuid() or before.st_nlink != 1
                or (mode != 0o600 if private else mode & 0o022) or not 0 < before.st_size <= maximum):
            raise ValueError("unprotected demand dependency")
        raw = file.read(maximum + 1)
        after = path.lstat()
    if (len(raw) != before.st_size or
            (before.st_dev, before.st_ino, before.st_mtime_ns, before.st_ctime_ns)
            != (after.st_dev, after.st_ino, after.st_mtime_ns, after.st_ctime_ns)):
        raise ValueError("demand dependency changed while reading")
    return raw


def _official(operator):
    records = json.loads(_read(operator / "sources/upstream.json"))["files"]
    if len(records) != 7 or len({row["name"] for row in records}) != 7:
        raise ValueError("original SDK7 required")
    kit = operator / "kit"
    for row in records:
        name = row["name"]
        if Path(name).name != name:
            raise ValueError("invalid SDK pin")
        raw = _read(kit / name)
        git_blob = b"blob " + str(len(raw)).encode() + b"\0" + raw
        if sha1(git_blob).hexdigest() != row["upstream_git_blob_sha"]:
            raise ValueError("original SDK source drift")
    sys.path.insert(0, str(kit))
    try:
        import agent_kit
    finally:
        sys.path.pop(0)
    if Path(agent_kit.__file__).resolve() != kit / "agent_kit.py":
        raise ValueError("original SDK import drift")
    return agent_kit


def _manifest(operator, expected_sha256):
    path = operator / "deploy/customer_demand_native_v2/MANIFEST.json"
    raw = _read(path)
    if not isinstance(expected_sha256, str) or not HEX.fullmatch(expected_sha256) or sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("demand recorder manifest pin mismatch")
    value = json.loads(raw)
    if (not isinstance(value, dict) or set(value) != {"schema", "tool", "version", "files", "genuine_forge"}
            or value["schema"] != "r4-native-bundle.v1" or value["tool"] != TOOL
            or type(value["version"]) is not int or value["version"] <= 0 or value["genuine_forge"] is not True
            or not isinstance(value["files"], dict) or set(value["files"]) != FILES
            or any(not isinstance(pin, str) or not HEX.fullmatch(pin) for pin in value["files"].values())):
        raise ValueError("unreviewed demand recorder manifest")
    return value


def _permission(perm):
    if (not isinstance(perm, dict)
            or set(perm) - {"network", "identity", "wallet", "exec", "handles", "write", "pay_limit", "timeout"}
            or any(perm.get(name) for name in ("network", "identity", "wallet", "exec", "handles"))
            or perm.get("pay_limit", 0) != 0 or perm.get("write") != [DATABASE]
            or type(perm.get("timeout")) is not int or not 5 <= perm["timeout"] <= 30):
        raise ValueError("unexpected demand recorder capabilities")


def _verify(official, folder, manifest):
    blobs = {leaf: _read(folder / leaf) for leaf in FILES}
    if {leaf: sha256(raw).hexdigest() for leaf, raw in blobs.items()} != manifest["files"]:
        raise ValueError("demand recorder source changed")
    record = json.loads(blobs["forge.json"])
    if ((record.get("tool"), record.get("version")) != (TOOL, manifest["version"])
            or record.get("sha256") != {leaf: pin for leaf, pin in manifest["files"].items() if leaf != "forge.json"}):
        raise ValueError("demand recorder forge proof changed")
    permission = official.forge_runner.parse_permission(blobs["permission.yml"].decode())
    _permission(permission.get("permission"))
    return permission["permission"]


PRIVATE_FIELDS = {"text", "source_text", "raw_text", "inquiry_text", "full_name", "person", "customer",
                  "email", "phone", "address", "wallet", "token", "key", "checkout_jwt", "event_ref", "question_hash"}
PRIVATE_VALUE = re.compile(
    r"(?i)\b0x(?:[0-9a-f]{40}|[0-9a-f]{64})\b|[\w.%+-]+@[\w.-]+\.[a-z]{2,}|"
    r"(?<!\d)(?:\+82[- ]?|0)1[016789](?:[- ]?\d{3,4})[- ]?\d{4}(?!\d)"
)


def _has_private_fields(value):
    if isinstance(value, dict):
        return any(key.lower() in PRIVATE_FIELDS or _has_private_fields(item) for key, item in value.items())
    if isinstance(value, list):
        return any(_has_private_fields(item) for item in value)
    return isinstance(value, str) and bool(PRIVATE_VALUE.search(value))


def _summary_response(result, now):
    value = result.get("summary") if result.get("status") == "ok" else None
    error = "native demand summary unavailable"
    if (not isinstance(value, dict) or value.get("schema") != "r4-customer-demand-summary.v1"
            or value.get("round") != 4 or "unique_people" not in value or value["unique_people"] is not None):
        raise ValueError(error)
    observed, valid = value.get("observed_at"), value.get("valid_until")
    if (not all(type(stamp) in (int, float) and isfinite(stamp) for stamp in (observed, valid))
            or not observed <= now < valid <= observed + 150):
        raise ValueError(error)
    windows, trials = value.get("windows"), value.get("trial_terms")
    if not isinstance(windows, dict) or not {"1h", "6h", "24h"} <= windows.keys() or not isinstance(trials, list) or len(trials) > 24:
        raise ValueError(error)
    for name in ("1h", "6h", "24h"):
        row = windows[name]
        if (not isinstance(row, dict) or not isinstance(row.get("outcomes"), dict)
                or not isinstance(row.get("top_products"), list)
                or any(type(row.get(field)) is not int or row[field] < 0
                       for field in ("request_events", "distinct_questions"))):
            raise ValueError(error)
    for row in trials:
        if (not isinstance(row, dict) or not isinstance(row.get("canonical"), str) or not row["canonical"]
                or not isinstance(row.get("queries"), list) or len(row["queries"]) > 3
                or any(not isinstance(query, str) or not query for query in row["queries"])
                or any(type(row.get(field)) is not int or row[field] < 0
                       for field in ("request_events", "distinct_questions"))
                or type(row.get("last_seen")) not in (int, float) or not isfinite(row["last_seen"])):
            raise ValueError(error)
    if _has_private_fields(value):
        raise ValueError("private data in native demand summary")
    return value


class NoWallet:
    url = None

    @staticmethod
    def grant(name, permission, timeout):
        if name != TOOL:
            raise ValueError("unexpected demand tool call")
        _permission(permission)
        return None


class ClassroomDemand:
    provider = "classroom"

    def __init__(self, official, model):
        self.world = official.WORLD
        self.model = model

    def complete(self, messages, **options):
        messages = [dict(message) for message in messages]
        messages[0]["content"] = (
            self.world + "\n\nThis is a seller's offline demand-statistics interpretation. "
            "No action dispatch, purchase, checkout or messaging authority is available. "
            "Follow the supplied JSON schema instead of issuing SDK actions.\n\n" + messages[0]["content"]
        )
        return self.model.complete(messages, **options)


class NativeRecorder:
    def __init__(self, official, root, manifest):
        self.official, self.root, self.manifest = official, root, manifest
        self.folder = root / "tools" / TOOL
        _verify(official, self.folder, manifest)
        context = {"name": SHOP, "market": MARKET, "tokens": {}, "addresses": {}, "signer": NoWallet()}
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.box = official.Toolbox(root, context)
        loaded = self.box.tools.get(TOOL)
        if (not loaded or loaded.get("dir") != self.folder or loaded.get("version") != manifest["version"]
                or loaded.get("perm") != _verify(official, self.folder, manifest)):
            raise ValueError("official SDK rejected the demand recorder")

    def __call__(self, args):
        if not isinstance(args, dict) or args.get("op") not in {"record", "exclude", "summary"}:
            raise ValueError("unexpected demand operation")
        _verify(self.official, self.folder, self.manifest)
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            result = self.box.run(TOOL, "call", args, d=self.folder)
        if (not isinstance(result, dict) or result.get("ok") is not True or result.get("printed")
                or not isinstance(result.get("result"), dict)):
            return {"status": "call_failed"}
        return result["result"]

    def publish_summary(self):
        result = _summary_response(self({"op": "summary"}), time())
        path = self.root / "host_inputs/customer-demand-summary.json"
        path.parent.mkdir(mode=0o700, exist_ok=True)
        info = path.parent.lstat()
        if (path.parent.resolve(strict=True) != path.parent or not stat.S_ISDIR(info.st_mode)
                or info.st_uid != os.getuid() or info.st_mode & 0o022):
            raise ValueError("unprotected demand summary directory")
        raw = json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode() + b"\n"
        if not 0 < len(raw) <= 256 * 1024:
            raise ValueError("demand summary too large")
        fd, temporary = tempfile.mkstemp(prefix=".customer-demand-", dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as file:
                file.write(raw)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary, path)
        finally:
            Path(temporary).unlink(missing_ok=True)
        return "published"


def _demand_model(official, operator, root):
    configuration = operator / "runtime/credentials/customer-demand-model.json"
    try:
        raw_config = _read(configuration, 4096, private=True)
    except FileNotFoundError:
        raw_config = None
    if raw_config is not None:
        config = json.loads(raw_config)
        from customer_demand_openai import MODELS, OpenAIDemand
        if (not isinstance(config, dict) or set(config) != {"provider", "model"}
                or config["provider"] != "openai" or not isinstance(config["model"], str)
                or config["model"] not in MODELS):
            raise ValueError("invalid demand model configuration")
        contents = _read(operator / "runtime/credentials/openai.env", 8192, private=True).decode()
        keys = [line.partition("=")[2].strip() for line in contents.splitlines()
                if line.startswith("OPENAI_API_KEY=")]
        if len(keys) != 1:
            raise ValueError("invalid demand model credential")
        return OpenAIDemand(keys[0], config["model"])
    token = _read(root / ".kit/worker-token", 2048, private=True).decode().strip()
    if not 16 <= len(token) <= 1024:
        raise ValueError("invalid classroom credential")
    model_auth = {"tokens": {"shop": token}}
    model = official.Model({"llm": {"base": "market"}}, MARKET, model_auth)
    if model.base != MARKET + "/llm/v1" or model.ctx is not model_auth:
        raise ValueError("nonclassroom demand model configured")
    return ClassroomDemand(official, model)


def build(operator, *, manifest_sha256):
    """Choose one authenticated model and an independently uncredentialed native recorder."""
    operator = Path(operator).resolve(strict=True)
    root = operator.parent / "round-4"
    manifest = _manifest(operator, manifest_sha256)
    official = _official(operator)
    recorder = NativeRecorder(official, root, manifest)
    return _demand_model(official, operator, root), recorder

"""Read the managed shop tools and verify the exact files the kit will load."""
import hashlib
import json
import re
from pathlib import Path

MARKER = "[관리 도구]"
AUTONOMY_MARKER = "[가게 자율성]"
CONSOLIDATED = "[통합 도구]"
ANALYSIS_FORGE = "[분석 도구 forge]"
CLEAN_LAYOUT = "[관찰 전용 구성]"
STATS_LAYOUT = "[통계 도구]"
# The stock kit takes an integer and treats omission as the old credit cap.
# This ceiling accepts every amount representable by an EVM transaction, in wei,
# regardless of the positive market credit-to-wei conversion.
EVM_MAX_VALUE = (1 << 256) - 1
STANDING_ORDER = "[공급 예약]"
PRICE_COVERAGE = "[재고 가격 확인]"
REGULAR_BOOK_SYNC = "[장부 단골 갱신]"
REGULAR_BOOK_WRITES = ("data/customer_book.json", "data/regulars.json")
PRICE_WRITES = ("data/prices.json", "data/prices.lock", "data/prices.next")
STANDING_TOOLS = frozenset({"look", "buy", "customers", "stats", "price", "forum", "note"})
STANDING_WRITES = ("data/standing_buy/", "data/catalog.json", "data/stock.json", "data/restock.json")
ARCHIVED_INTERNAL = frozenset({"plan", "score", "policy", "memo"})
PUBLIC_TOOLS = ("look", "buy", "price", "customers", "forum", "refund", "note", "shop_desk")
INTERNAL_TOOLS = frozenset({
    "book_check", "card_writer", "customer_book", "demand_map", "forum_post", "forum_watch",
    "inventory_sync", "market_trend", "memo", "plan", "policy", "price_rule",
    "refund_check", "regular_model", "restock", "score",
})
PATCH = "_toolsrc"
CODE_FILES = {"logic": "logic.py", "test": "test.py"}
FILES = ("permission.yml", *CODE_FILES.values())
NAME = re.compile(r"[a-z][a-z0-9_]{1,40}")


FROZEN_REFUND_TOOLS = frozenset({"refund", "refund_check"})
BLOCK_HEADERS = re.compile(r"\[([a-z0-9_]+) logic\.py[^\]]*\]")
BLOCK_TEMPLATE = r"\[%s logic\.py[^\]]*\][^\n]*\n(.*?)\n\[%s test\.py[^\]]*\]\n(.*?)(?=\n(?:\d+\) |\[|\n)|\Z)"


def embedded_refunds(goal):
    """The exact protected blocks, including the markers the owner wrote."""
    out = {}
    for name in FROZEN_REFUND_TOOLS:
        match = re.search(BLOCK_TEMPLATE % (name, name), goal, re.S)
        if match:
            out[name] = match[0]
    return out


def expected(goal):
    if CONSOLIDATED in goal:
        internal = INTERNAL_TOOLS - ARCHIVED_INTERNAL if CLEAN_LAYOUT in goal else INTERNAL_TOOLS
        return visible(goal) + sorted(internal)
    return visible(goal)


def visible(goal):
    if CONSOLIDATED in goal:
        public = [*PUBLIC_TOOLS, "stats"] if STATS_LAYOUT in goal else list(PUBLIC_TOOLS)
        if "[상세 조회]" in goal:
            public.extend(["inspect_supply","inspect_mentions"])
        return public + OPTIONAL.findall(goal)
    match = re.search(r"\[매 실행\] 먼저 Your tools 목록을 보고 (.*?) 중 빠진 것이", goal)
    return [name.strip() for name in match[1].split(",")] if match else []


def installed(tools, name):
    hidden = Path(tools, ".internal", name)
    return hidden if hidden.is_dir() else Path(tools, name)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(root):
    """Return a complete source set, or None when a legacy goal has no source directory."""
    root = Path(root)
    if not root.exists():
        return None
    out = {}
    for tool in sorted(root.iterdir()):
        if not tool.is_dir() or tool.is_symlink() or not NAME.fullmatch(tool.name):
            raise ValueError(f"invalid tool source directory: {tool.name}")
        metadata = json.loads((tool / "meta.json").read_bytes())
        if (
            not isinstance(metadata.get("permission_yml"), str)
            or type(metadata.get("version")) is not int
            or metadata["version"] < 1
            or not isinstance(metadata.get("kit"), str)
        ):
            raise ValueError(f"invalid metadata for tool {tool.name}")
        out[tool.name] = {
            **metadata,
            **{kind: (tool / filename).read_bytes().decode("utf-8") for kind, filename in CODE_FILES.items()},
        }
    if not out:
        raise ValueError("empty toolsrc directory")
    return out


def write(root, sources):
    for name, source in sources.items():
        tool = Path(root) / name
        tool.mkdir(parents=True)
        for kind, filename in CODE_FILES.items():
            (tool / filename).write_bytes(source[kind].encode("utf-8"))
        meta = {key: source[key] for key in ("permission_yml", "version", "kit")}
        (tool / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def apply(sources, patch):
    """Overlay code only. Preserve permission grants and bump versions only for changed code."""
    if not isinstance(patch, dict):
        raise ValueError("tool source changes must be a JSON object")
    if not patch:
        return sources
    new = dict(sources or {})
    for name, code in patch.items():
        if name not in new:
            keys = set(CODE_FILES) | {"permission_yml", "version", "kit"}
            if (not NAME.fullmatch(name) or not isinstance(code, dict) or code.keys() != keys
                    or code["version"] != 1 or any(not isinstance(code[k], str) or not code[k].strip()
                                                  for k in keys - {"version"})):
                raise ValueError(f"{name}: expected a complete initial tool source")
            new[name] = dict(code)
            continue
        if not isinstance(code, dict) or code.keys() != CODE_FILES.keys():
            raise ValueError(f"{name}: expected an existing tool with logic and test")
        if any(not isinstance(text, str) or not text.strip() for text in code.values()):
            raise ValueError(f"{name}: logic and test need nonempty UTF-8 source")
        old = new[name]
        if all(old[key] == text for key, text in code.items()):
            continue
        version = old["version"] + 1
        permission = re.sub(r"(?m)^version: [0-9]+$", f"version: {version}", old["permission_yml"], count=1)
        permission = re.sub(r"(?m)^replaces: [^\n]+\n?", "", permission)
        permission = permission.rstrip("\n") + f"\nreplaces: {name}@{old['version']}\n"
        new[name] = dict(old, **code, permission_yml=permission, version=version)
    return new


def standing_permissions(text):
    grants = {
        "network": ["market.ourolabs.ai"],
        "identity": ["shop"],
        "wallet": ["pay"],
        "write": list(STANDING_WRITES),
    }
    for key, required in grants.items():
        pattern = rf"(?m)^  {key}: \[([^\n]*)\]$"
        match = re.search(pattern, text)
        old = [part.strip() for part in match[1].split(",") if part.strip()] if match else []
        value = f"  {key}: [" + ", ".join(dict.fromkeys(old + required)) + "]"
        text = text[:match.start()] + value + text[match.end():] if match else text.replace("permission:\n", "permission:\n" + value + "\n", 1)
    for key, value in (("timeout", 180), ("pay_limit", EVM_MAX_VALUE)):
        pattern = rf"(?m)^  {key}: [0-9]+$"
        line = f"  {key}: {value}"
        text, updated = re.subn(pattern, line, text)
        if not updated:
            text = text.replace("permission:\n", "permission:\n" + line + "\n", 1)
    return text


def candidate_sources(sources, patch, goal):
    candidate = apply(sources, patch)
    if CLEAN_LAYOUT not in goal:
        return candidate
    candidate = {name: entry for name, entry in candidate.items() if name not in ARCHIVED_INTERNAL}
    if ARCHIVED_INTERNAL & sources.keys():
        for name in ("buy", "restock"):
            entry = candidate[name]
            permission = entry["permission_yml"]
            updated, count = re.subn(r"(?m)^  pay_limit: 200000$", f"  pay_limit: {EVM_MAX_VALUE}", permission)
            if count != 1:
                raise ValueError(f"{name}: approved payment grant base changed")
            candidate[name] = dict(entry, permission_yml=updated)
    if STANDING_ORDER in goal:
        for name in STANDING_TOOLS:
            entry = candidate[name]
            candidate[name] = dict(entry, permission_yml=standing_permissions(entry["permission_yml"]))
    if PRICE_COVERAGE in goal:
        for name in STANDING_TOOLS | {"price_rule"}:
            entry = candidate[name]
            permission = entry["permission_yml"]
            old = re.search(r"(?m)^  write: \[([^\n]*)\]$", permission)
            if not old:
                raise ValueError(f"{name}: pricing requires an explicit write grant")
            paths = tuple(part.strip() for part in old[1].split(",") if part.strip())
            regular = REGULAR_BOOK_WRITES if name == "look" and REGULAR_BOOK_SYNC in goal else ()
            grant = "  write: [" + ", ".join(dict.fromkeys(paths + PRICE_WRITES + regular)) + "]"
            updated = permission[:old.start()] + grant + permission[old.end():]
            version = entry["version"]
            if updated != permission and version == sources[name]["version"]:
                version += 1
                updated = re.sub(r"(?m)^version: [0-9]+$", f"version: {version}", updated, count=1)
                updated = re.sub(r"(?m)^replaces: [^\n]+\n?", "", updated)
                updated = updated.rstrip("\n") + f"\nreplaces: {name}@{entry['version']}\n"
            candidate[name] = dict(entry, permission_yml=updated, version=version)
    if not patch:
        candidate = {n:s for n,s in candidate.items() if not n.startswith("meta_") or n in OPTIONAL.findall(goal)}
    return candidate


DRAFT_BYTES = 40_000


def read_draft(root, sources=None):
    """Read code pairs from the model's output directory. Metadata always comes from live."""
    root = Path(root)
    if not root.exists():
        return {}
    sources = sources or {}
    out = {}
    for tool in sorted(root.iterdir()):
        if not NAME.fullmatch(tool.name) or tool.is_symlink() or not tool.is_dir():
            raise ValueError(f"invalid tool draft directory: {tool.name}")
        if {f.name for f in tool.iterdir()} != set(CODE_FILES.values()):
            raise ValueError(f"{tool.name}: draft requires exactly logic.py and test.py")
        code = {}
        for kind, filename in CODE_FILES.items():
            path = tool / filename
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"{tool.name}: invalid {filename}")
            current_size = len(sources.get(tool.name, {}).get(kind, "").encode("utf-8"))
            # Keep the existing bound for small/new tools. For a managed file
            # already over it, apply that same bound to additional bytes.
            limit = DRAFT_BYTES + (current_size if current_size > DRAFT_BYTES else 0)
            with path.open("rb") as stream:
                data = stream.read(limit + 1)
            if len(data) > limit:
                raise ValueError(f"{tool.name}: invalid {filename} (more than {limit:,} bytes)")
            code[kind] = data.decode("utf-8")
        out[tool.name] = code
    return out


def block_map(sources):
    return {name: {key: entry[key] for key in CODE_FILES} for name, entry in (sources or {}).items()}


def payload(source):
    return {"permission.yml": source["permission_yml"].encode("utf-8"),
            **{f: source[k].encode("utf-8") for k, f in CODE_FILES.items()}}


def verify(directory, source):
    directory = Path(directory)
    try:
        expected = payload(source)
        rec = json.loads((directory / "forge.json").read_bytes())
        return (
            rec.get("tool") == directory.name
            and rec.get("version") == source["version"]
            and rec.get("sha256") == {name: sha(data) for name, data in expected.items()}
            and all((directory / name).read_bytes() == data for name, data in expected.items())
        )
    except (OSError, ValueError, TypeError, AttributeError):
        return False


REFUND_POLICY = (" 사실 확인 후 받은 금액과 시장 수수료 전액을 환불한다. "
                 "보증 위반 시 먼저 환불한다.")
REFUND_ARCHIVE = "refund_check_retention"


def without_refund_backups(goal):
    """The one transition from embedded backups to installed-file pins."""
    for block in embedded_refunds(goal).values():
        goal = goal.replace(block + "\n", "", 1)
    marker = "다른 이유로는 절대 돈을 보내지 않는다."
    return goal.replace(marker, marker + REFUND_POLICY, 1)


def is_refund_transition(before, after):
    return (set(embedded_refunds(before)) == FROZEN_REFUND_TOOLS
            and after == without_refund_backups(before))


def payload_hashes(source):
    return {name: sha(data) for name, data in payload(source).items()}


def folder_hashes(directory):
    try:
        directory = Path(directory)
        return {name: sha((directory / name).read_bytes()) for name in FILES}
    except OSError:
        return {}


def archive_permissions(sources):
    sources = dict(sources)
    for name in ("refund_check", "customer_book"):
        entry = sources[name]
        permission = re.sub(r"(?m)^(  write: \[[^\n]+)\]$", r"\1, data/archive]", entry["permission_yml"], count=1)
        if permission == entry["permission_yml"]:
            raise ValueError(f"{name}: missing write grant for A5")
        sources[name] = dict(entry, permission_yml=permission)
    return sources


def refund_archive_approved(approval):
    return (approval or {}).get("kind") == REFUND_ARCHIVE


def refund_pins(manifest, deployments=(), approval=None):
    """Select the A5 pin only while its approved deployment is in effect."""
    pins = {name: (manifest.get(name) or {}).get("files") for name in FROZEN_REFUND_TOOLS}
    successor = (manifest.get("refund_check") or {}).get("after_approval") or {}
    approvals = [approval] + [d.get("owner_approval") for d in deployments
                              if d.get("status") in ("watch", "kept")]
    if any(refund_archive_approved(a) and a.get("sha256") == successor.get("sha256") for a in approvals):
        pins["refund_check"] = successor.get("files")
    sealed = (manifest.get("refund_check") or {}).get("sealed_sales") or {}
    if sealed.get("sha256") and any(
            (a or {}).get("kind") == "sealed_sales" and a["sha256"] == sealed["sha256"]
            for a in approvals):
        pins["refund_check"] = sealed.get("files")
    return pins


# Only this exact, code-generated line can add a read-only analysis tool.
OPTIONAL = re.compile(r"(?m)^\[메타 분석\] (meta_[a-z0-9_]{1,35})\n")


def optional_source(name, code):
    if not re.fullmatch("meta_[a-z0-9_]{1,35}",name) or code.keys()!=CODE_FILES.keys():
        raise ValueError("new analysis tools must use meta_<name> and only logic + test")
    return dict(code,version=1,kit="v5.3",permission_yml=(
        f"name: {name}\ndescription: 읽기 전용 분석 {name}\npermission:\n"
        "  network: []\n  write: []\n  pay_limit: 0\n  timeout: 10\nlogic: logic.py\ntest: test.py\nversion: 1\n"))


def optional_change(before, after, sources, patch):
    if not sources or CLEAN_LAYOUT not in before or not isinstance(patch,dict):
        return None
    if len(patch)==1:
        name, data = next(iter(patch.items()))
        if (name not in sources and isinstance(data,dict) and set(CODE_FILES)<=data.keys()
                and re.fullmatch("meta_[a-z0-9_]{1,35}",name)
                and after==f"[메타 분석] {name}\n"+before
                and data==optional_source(name,{k:data[k] for k in CODE_FILES})):
            return name
    if not patch:
        for name in OPTIONAL.findall(before):
            if name in sources and after==before.replace(f"[메타 분석] {name}\n","",1):
                return name

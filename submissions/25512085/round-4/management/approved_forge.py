"""Shop-side preview and exact-byte validation. No runner or publisher here."""
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import re
import time

PILOT = "supply_batch"
FILES = ("permission.yml", "logic.py", "test.py")
SHA = re.compile(r"[0-9a-f]{64}")
RID = re.compile(r"[0-9a-f]{32}")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def switch_enabled(path):
    """Read on every decision. Missing, malformed or redirected means off."""
    try:
        path = Path(path)
        if path.resolve(strict=True) != path.absolute() or path.is_symlink():
            return False
        with path.open("rb") as stream:
            raw = stream.read(257)
        if len(raw) > 256:
            return False
        # No ambiguity about which value wins with repeated JSON keys.
        fields = json.loads(raw, object_pairs_hook=list)
        return (isinstance(fields, list) and len(fields) == 1 and isinstance(fields[0], tuple)
                and fields[0][0] == "enabled" and fields[0][1] is True)
    except (OSError, RuntimeError, ValueError):
        return False


def bounded_json(path, limit):
    path = Path(path)
    if path.resolve(strict=True) != path.absolute():
        raise ValueError("redirected gate input")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("gate input too large")
    return json.loads(raw)


def for_shop(mind):
    """Shop adapter. An absent installation or unready broker stays off."""
    root = mind.root.parent / "tool-forge" / "approved-forge"
    switch = root / "switch.json"

    def enabled():
        return "shop" in mind.roles and switch_enabled(switch)

    def gate():
        try:
            now = time.time()
            with mind.pending_lock:
                last = mind.last_a2a_at
                if (mind.a2a_active or mind._waiting_customers() or last is None
                        or not math.isfinite(last)):
                    return False
                age = time.monotonic() - last
            reservations = bounded_json(mind.root / "reserved_units.json", 512 * 1024)
            restock = bounded_json(root / "state" / "restock-status.json", 4096)
            return (quiet(False, age, reservations, restock, now)
                    and not mind.customers_busy(90))
        except (ValueError, OSError, TypeError, AttributeError):
            return False

    class Client:
        def offer(self):
            try:
                from approved_forge_broker import ShopClient
                return ShopClient(root).offer()
            except (ImportError, OSError, ValueError, TypeError, RuntimeError):
                return None

        def submit(self, pack):
            try:
                from approved_forge_broker import ShopClient
                return ShopClient(root).submit(pack)
            except (ImportError, OSError, ValueError, TypeError, RuntimeError):
                return {"ok": False, "status": "approved_forge_unavailable"}

    return ApprovedForge(Client(), gate, enabled=enabled)


@dataclass(frozen=True)
class Package:
    request_id: str
    approval_digest: str
    expires_at: int
    bundle_sha: str
    files: tuple


def validate(meta, files, now, *, allowed_tool=PILOT):
    """The caller must read from an operations-only, authenticated source."""
    expected = {"schema", "request_id", "tool", "expires_at", "base_bundle_sha",
                "version", "sha256", "review_sha"}
    if not isinstance(meta, dict) or set(meta) != expected:
        raise ValueError("approval schema")
    request = meta["request_id"]
    if (type(meta["schema"]) is not int or meta["schema"] != 1 or not isinstance(request, str)
            or not RID.fullmatch(request) or meta["tool"] != allowed_tool
            or not isinstance(allowed_tool, str) or not re.fullmatch(r"[a-z][a-z0-9_]{1,40}", allowed_tool)
            or meta["base_bundle_sha"] is not None
            or type(meta["version"]) is not int or meta["version"] != 1
            or type(meta["expires_at"]) is not int or not now < meta["expires_at"]
            or not isinstance(meta["review_sha"], str) or not SHA.fullmatch(meta["review_sha"])):
        raise ValueError("approval scope")
    if set(files) != set(FILES) or any(type(b) is not bytes or not 0 < len(b) <= 200_000
                                       for b in files.values()):
        raise ValueError("approved bytes")
    if sum(map(len, files.values())) > 600_000:
        raise ValueError("package size")
    hashes = {f: digest(files[f]) for f in FILES}
    if hashes != meta["sha256"]:
        raise ValueError("approval hash mismatch")
    bundle = {"name": allowed_tool, "version": 1, "sha256": hashes}
    return Package(request, digest(canonical(meta)), meta["expires_at"],
                   digest(canonical(bundle)), tuple(files[f] for f in FILES))


def quiet(busy, last_quiet, reservations, restock, now):
    """Gate accepts only affirmative, fresh readings; never guesses quiet."""
    if busy is not False or type(last_quiet) not in (float, int) or not 90 <= last_quiet < float("inf"):
        return False
    if not isinstance(reservations, dict) or any(
        not isinstance(r, dict) or type(r.get("until")) not in (float, int)
        or not 0 <= r["until"] <= now for r in reservations.values()
    ):
        return False
    return (isinstance(restock, dict) and restock.get("open") is False
             and type(restock.get("now")) in (int, float) and abs(now - restock["now"]) <= 15
             and type(restock.get("opens_at")) in (int, float)
             and max(now, restock["now"]) < restock["opens_at"] < float("inf"))


class ApprovedForge:
    """Broker contract: submit/poll are nonblocking, never install from Shop.

    A trusted broker must independently revalidate approval, actual permission
    policy, sandbox evidence, and a fresh idle proof at pointer publication.
    The broker owns durable per-request idempotence and truthful forge logging.
    Without that broker, the default instance exposes no approved action.
    """
    def __init__(self, broker=None, gate=lambda: False, clock=time.time, *, enabled=lambda: False):
        self.broker, self.gate, self.clock, self.enabled = broker, gate, clock, enabled

    def offer(self):
        if self.broker is None or not self.enabled() or not self.gate():
            return None
        pack = self.broker.offer()
        if not isinstance(pack, Package) or pack.expires_at <= self.clock() or not self.enabled():
            return None
        return {"approved_request_id": pack.request_id, "approval_digest": pack.approval_digest}

    def execute(self, args):
        if set(args) != {"approved_request_id", "approval_digest"}:
            return {"ok": False, "status": "invalid_approval_reference"}
        if self.broker is None or not self.enabled():
            return {"ok": False, "status": "approved_forge_disabled"}
        if not self.gate():
            return {"ok": False, "status": "deferred_customer_or_restock"}
        pack = self.broker.offer()
        if (not isinstance(pack, Package) or pack.expires_at <= self.clock()
                or (pack.request_id, pack.approval_digest) !=
                   (args["approved_request_id"], args["approval_digest"])):
            return {"ok": False, "status": "approval_mismatch"}
        if not self.enabled():
            return {"ok": False, "status": "approved_forge_disabled"}
        if not self.gate():
            return {"ok": False, "status": "deferred_customer_or_restock"}
        return self.broker.submit(pack)

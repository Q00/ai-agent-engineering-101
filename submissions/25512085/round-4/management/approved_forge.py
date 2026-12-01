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
TOOL = re.compile(r"[a-z][a-z0-9_]{1,40}")
RESERVED = {"sales_handler", "forge_tool", "read_tool", "reply", "write_note", "sleep"}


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


def for_shop(mind, log=lambda _: None):
    """Shop adapter. An absent installation or unready broker stays off."""
    root = mind.root.parent / "tool-forge" / "approved-forge"
    switch = root / "switch.json"
    last_trace = {}

    def trace(event, **fields):
        if event in ("gate", "poll", "switch", "delivery_skip"):
            key = {name: fields[name] for name in fields if not name.endswith("_s")}
            if last_trace.get(event) == key:
                return
            last_trace[event] = key
        try:
            log("[approved-forge] " + canonical({"event": event, **fields}).decode("ascii"))
        except (OSError, UnicodeError):
            pass

    def enabled():
        value = "shop" in mind.roles and switch_enabled(switch)
        if "shop" in mind.roles:
            trace("switch", enabled=value)
        return value

    def gate():
        fields = dict(a2a_active=None, a2a_pending=None, inquiry_age_s=None,
                      inquiry_quiet=False, reservations_active=None, reservations_valid=False,
                      restock_open=None, restock_fresh=False, restock_closed=False,
                      supply_idle=False, allowed=False)
        try:
            now = time.time()
            with mind.pending_lock:
                last = mind.last_a2a_at
                fields.update(a2a_active=mind.a2a_active, a2a_pending=len(mind._waiting_customers()))
                age = time.monotonic() - last if last is not None and math.isfinite(last) else None
            if age is not None and math.isfinite(age):
                fields.update(inquiry_age_s=int(age), inquiry_quiet=age >= 90)
            try:
                reservations = bounded_json(mind.root / "reserved_units.json", 512 * 1024)
                if isinstance(reservations, dict) and all(
                        isinstance(row, dict) and type(row.get("until")) in (int, float)
                        and 0 <= row["until"] < float("inf") for row in reservations.values()):
                    fields.update(reservations_valid=True, reservations_active=sum(
                        row["until"] > now for row in reservations.values()))
            except (ValueError, OSError, RuntimeError) as exc:
                fields["reservations_error"] = getattr(exc, "winerror", None) or type(exc).__name__
            try:
                restock = bounded_json(root / "state" / "restock-status.json", 4096)
                if isinstance(restock, dict):
                    open_flag, seen = restock.get("open"), restock.get("now")
                    if type(open_flag) is bool:
                        fields["restock_open"] = open_flag
                    if type(seen) in (int, float) and math.isfinite(seen):
                        fields.update(restock_age_s=int(now - seen), restock_fresh=abs(now - seen) <= 15)
                    fields["restock_closed"] = quiet(False, 90, {}, restock, now)
            except (ValueError, OSError, RuntimeError) as exc:
                fields["restock_error"] = getattr(exc, "winerror", None) or type(exc).__name__
            activity = getattr(mind.toolbox, "forge_supply_activity", None)
            fields["supply_idle"] = activity is not None and activity.idle()
            fields["allowed"] = (fields["a2a_active"] == fields["a2a_pending"] == 0
                                 and fields["inquiry_quiet"] and fields["reservations_valid"]
                                 and fields["reservations_active"] == 0 and fields["restock_closed"]
                                 and fields["supply_idle"] and not mind.customers_busy(90))
        except (ValueError, OSError, TypeError, AttributeError, RuntimeError, OverflowError) as exc:
            fields["error"] = getattr(exc, "winerror", None) or type(exc).__name__
        trace("gate", **fields)
        return fields["allowed"]

    class Client:
        def offer(self):
            try:
                from approved_forge_broker import ShopClient
                return ShopClient(root, report=trace).offer()
            except (ImportError, OSError, ValueError, TypeError, RuntimeError) as exc:
                trace("poll", result="error", error=getattr(exc, "winerror", None) or type(exc).__name__)
                return None

        def submit(self, pack):
            try:
                from approved_forge_broker import ShopClient
                return ShopClient(root, report=trace).submit(pack)
            except (ImportError, OSError, ValueError, TypeError, RuntimeError) as exc:
                trace("submit", result="error", error=getattr(exc, "winerror", None) or type(exc).__name__)
                return {"ok": False, "status": "approved_forge_unavailable"}

    return ApprovedForge(Client(), gate, enabled=enabled, trace=trace)


@dataclass(frozen=True)
class Package:
    request_id: str
    approval_digest: str
    expires_at: int
    bundle_sha: str
    files: tuple
    tool: str
    version: int
    base_bundle_sha: str | None


def validate(meta, files, now, *, allowed_tool=None):
    """The caller must read from an operations-only, authenticated source."""
    expected = {"schema", "request_id", "tool", "expires_at", "base_bundle_sha",
                "version", "sha256", "review_sha"}
    if not isinstance(meta, dict) or set(meta) != expected:
        raise ValueError("approval schema")
    request = meta["request_id"]
    tool, ver, base = meta["tool"], meta["version"], meta["base_bundle_sha"]
    if (type(meta["schema"]) is not int or meta["schema"] != 1 or not isinstance(request, str)
            or not RID.fullmatch(request) or not isinstance(tool, str) or not TOOL.fullmatch(tool)
            or tool in RESERVED or (allowed_tool is not None and tool != allowed_tool)
            or type(ver) is not int or not 1 <= ver <= 2**31 - 1
            or (base is None and ver != 1)
            or (base is not None and (not isinstance(base, str) or not SHA.fullmatch(base) or ver < 2))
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
    bundle = {"name": tool, "version": ver, "sha256": hashes}
    return Package(request, digest(canonical(meta)), meta["expires_at"],
                   digest(canonical(bundle)), tuple(files[f] for f in FILES), tool, ver, base)


def non_a2a(pack, parser):
    parsed = parser(pack.files[0].decode("utf-8"))
    if (not isinstance(parsed, dict) or parsed.get("name") != pack.tool
            or type(parsed.get("version")) is not int or parsed["version"] != pack.version
            or not isinstance(parsed.get("permission"), dict)):
        raise ValueError("invalid tool permission metadata")
    perm = parsed["permission"]
    handles = perm.get("handles", [])
    if not isinstance(handles, list) or any(not isinstance(kind, str) for kind in handles):
        raise ValueError("invalid handles")
    if any(kind.strip().casefold() == "a2a" for kind in handles):
        raise ValueError("A2A tools must use the existing deployment path")
    if perm.get("exec"):
        raise ValueError("forbidden exec permission")
    return pack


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
    def __init__(self, broker=None, gate=lambda: False, clock=time.time, *, enabled=lambda: False,
                 trace=lambda *_args, **_fields: None):
        self.broker, self.gate, self.clock, self.enabled = broker, gate, clock, enabled
        self.trace = trace
        self.delivered_requests = set()

    def prompt(self, offer):
        if not offer or offer["approved_request_id"] in self.delivered_requests:
            return None
        args = {"approved_request": offer["approved_request_id"]}
        return ("Submit the approved tool package now with exactly this JSON move: "
                + json.dumps({"action": "forge_tool", "args": args}, sort_keys=True)
                + ". Do not send any source, files, digest, or other tool proposal.")

    def delivery(self, text, offer=None):
        if offer:
            self.delivered_requests.add(offer["approved_request_id"])
        self.trace("delivery", delivered=True, text_sha256=digest(text.encode("utf-8")))

    def delivery_skip(self, reason):
        self.trace("delivery_skip", delivered=False, reason=reason)

    def call_result(self, args, result):
        approved = bool({"approved_request", "approved_request_id", "approval_digest"} & args.keys())
        known = {"invalid_approval_reference", "approved_forge_disabled", "deferred_customer_or_restock",
                 "approval_mismatch", "approved_forge_unavailable", "duplicate", "queued_for_isolated_test",
                 "customer_priority"}
        status = result.get("status") if isinstance(result, dict) else None
        self.trace("forge_call", approved=approved,
                   result=status if isinstance(status, str) and status in known else "ordinary_or_unknown")

    def offer(self):
        if self.broker is None or not self.enabled() or not self.gate():
            return None
        pack = self.broker.offer()
        if not isinstance(pack, Package) or pack.expires_at <= self.clock() or not self.enabled():
            return None
        return {"approved_request_id": pack.request_id, "approval_digest": pack.approval_digest}

    def execute(self, args):
        short = set(args) == {"approved_request"} and isinstance(args["approved_request"], str) and RID.fullmatch(args["approved_request"])
        legacy = set(args) == {"approved_request_id", "approval_digest"}
        if not (short or legacy):
            return {"ok": False, "status": "invalid_approval_reference"}
        if self.broker is None or not self.enabled():
            return {"ok": False, "status": "approved_forge_disabled"}
        if not self.gate():
            return {"ok": False, "status": "deferred_customer_or_restock"}
        pack = self.broker.offer()
        if not isinstance(pack, Package) or pack.expires_at <= self.clock():
            return {"ok": False, "status": "approval_mismatch"}
        if (short and pack.request_id != args["approved_request"]) or (legacy and
                (pack.request_id, pack.approval_digest) != (args["approved_request_id"], args["approval_digest"])):
            return {"ok": False, "status": "approval_mismatch"}
        if not self.enabled():
            return {"ok": False, "status": "approved_forge_disabled"}
        if not self.gate():
            return {"ok": False, "status": "deferred_customer_or_restock"}
        return self.broker.submit(pack)

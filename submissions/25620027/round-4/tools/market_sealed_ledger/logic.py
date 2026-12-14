"""Read this shop's sealed Round 4 ledger through the market's official proof API."""
import base64
import fcntl
import hashlib
import hmac
import json
import os
import re
from pathlib import Path
import tempfile
import threading
import time

HEX = re.compile(r"[a-f0-9]{64}")
SALT = re.compile(r"[a-f0-9]{32}")
LEDGER = "sealed-ledger.jsonl"
TRACK = "sealed-ledger-tracking.json"
AUTH = "sealed-ledger-auth.json"
POLICY = "sealed-checkout-policy.json"
TRIAL = "sealed-checkout-trial.json"


def canon(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value):
    if not isinstance(value, str):
        return None
    if HEX.fullmatch(value):
        return value
    try:
        raw = base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
    except ValueError:
        return None
    return raw.hex() if len(raw) == 32 and base64.urlsafe_b64encode(raw).decode().rstrip("=") == value else None


def shop_key(value):
    return str(value or "").strip().rstrip("/").casefold()


def is_sealed(row):
    return (row.get("round") == 4 and row.get("kind") in ("settle", "broken")
            and "sealed" in (row.get("data") or {}))


def checked(public, response):
    if not is_sealed(public) or not isinstance(response, list) or len(response) != 1:
        return None
    record, = response
    if not isinstance(record, dict):
        return None
    stub, data, salt = public["data"], record.get("data"), record.get("salt")
    sealed = stub.get("sealed")
    if (not isinstance(data, dict) or not isinstance(salt, str) or not SALT.fullmatch(salt)
            or not isinstance(sealed, str) or not HEX.fullmatch(sealed)
            or record.get("seq") != public["seq"] or record.get("kind") != public["kind"]
            or record.get("sealed") != sealed
            or not stub.get("order") or data.get("order") != stub["order"]
            or not stub.get("shop") or shop_key(data.get("shop")) != shop_key(stub["shop"])):
        return None
    if not hmac.compare_digest(hashlib.sha256(salt.encode() + canon(data)).hexdigest(), sealed):
        return None
    if public["kind"] == "settle":
        amount, fee = data.get("amount"), data.get("shop_fee")
        if (not all(isinstance(data.get(k), str) and data[k] for k in ("buyer", "unit", "sku"))
                or type(amount) is not int or type(fee) is not int or not 0 <= fee < amount
                or not digest(data.get("checkout_hash"))
                or not HEX.fullmatch(str(data.get("tx_hash", "")).removeprefix("0x"))):
            return None
    if public["kind"] == "broken" and data.get("hours_after_sale") != stub.get("hours_after_sale"):
        return None
    return {**public, "data": data, "sealed_hash": sealed}


def read_json(path, default):
    try:
        with path.open("rb") as stream:
            return json.load(stream)
    except FileNotFoundError:
        return default


def read_verified(root):
    path = root / LEDGER
    try:
        with path.open("rb") as stream:
            return {row["seq"]: row for line in stream if line.strip() for row in (json.loads(line),)}
    except FileNotFoundError:
        return {}


def atomic(path, payload):
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}-", delete=False) as stream:
        stage = Path(stream.name)
        try:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
            stage.replace(path)
        finally:
            stage.unlink(missing_ok=True)


def save(path, value):
    atomic(path, canon(value) + b"\n")


def matching(stub, verified):
    row = verified.get(stub["seq"])
    if (not row or row.get("sealed_hash") != stub["data"].get("sealed")
            or any(row.get(k) != stub.get(k) for k in ("seq", "hash", "kind", "round", "ts"))
            or any(row["data"].get(k) != stub["data"].get(k) for k in ("shop", "order"))):
        return None
    return row


def merge(rows, verified):
    seen = set()
    result = []
    for row in rows:
        if row["seq"] not in seen:
            seen.add(row["seq"])
            if is_sealed(row):
                row = matching(row, verified) or row
            result.append(row)
    return result


def ledger_get(fetch, root):
    """Wrap an internal JSON client while retaining the original public pagination."""
    def get(path, *args, **kwargs):
        result = fetch(path, *args, **kwargs)
        if path.startswith("/api/ledger?after="):
            return merge(result, read_verified(root))
        return result
    return get


def update_trade_events(root, catalog, verified):
    import sqlite3
    from contextlib import closing

    entries = []
    for seq, row in sorted(verified.items()):
        data = row["data"]
        unit = data.get("unit")
        if not unit:
            continue
        stamp, key = int(row["ts"]), f"ledger:{seq}:{unit}"
        if row["kind"] == "settle":
            sku = data["sku"]
            grade = data.get("grade")
            entries.append((key, stamp, "sale", (catalog.get(sku) or {}).get("category"),
                            grade if grade in ("A", "B", "C") else None, data["amount"], 1, None, None, sku))
        elif row["kind"] == "broken":
            elapsed, warranty = data.get("hours_after_sale"), data.get("warranty_hours")
            if type(elapsed) in (int, float) and type(warranty) in (int, float) and 0 <= elapsed <= warranty and warranty > 0 and data.get("refunded") == 0:
                entries.append((key, stamp, "broken", None, None, None, 1, "warranty_review",
                                None, data["order"]))
    if not entries:
        return 0
    with closing(sqlite3.connect(root / "trades.sqlite3", timeout=2)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,ts INTEGER,kind TEXT,category TEXT,grade TEXT,price INTEGER,units INTEGER,reason TEXT,remark TEXT,ref TEXT)")
        db.executemany("INSERT OR IGNORE INTO events VALUES(?,?,?,?,?,?,?,?,?,?)", entries)
        return db.total_changes


def sync(root, public_get, private_get, names, *, now=None, max_pages=12, max_detail=40):
    now = int(time.time() if now is None else now)
    path = root / TRACK
    aliases = {shop_key(name) for name in names if name}
    owned_names = set(aliases)
    with (root / "sealed-ledger.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = read_json(path, {})
        aliases.update(state.get("aliases", []))
        cursor = int(state.get("cursor", 0))
        pending = dict(state.get("pending", {}))
        verified = read_verified(root)
        caught_up = False
        for _ in range(max_pages):
            page = public_get(f"/api/ledger?after={cursor}")
            if not isinstance(page, list) or len(page) > 500:
                raise ValueError("invalid public ledger page")
            for row in page:
                seq = row.get("seq")
                if type(seq) is not int or seq <= cursor:
                    raise ValueError("invalid public ledger cursor")
                cursor = seq
                data = row.get("data") or {}
                if (row.get("kind") == "join" and data.get("role") == "shop"
                        and shop_key(data.get("name")) in owned_names and data.get("url")):
                    aliases.add(shop_key(data["url"]))
                if is_sealed(row) and shop_key(data.get("shop")) in aliases and not matching(row, verified):
                    pending[str(seq)] = {"public": row, "status": "unverified"}
            if len(page) < 500:
                caught_up = True
                break
        added = []
        order = sorted(pending, key=lambda key: (pending[key].get("last_attempt", 0), int(key)))
        for key in order[:max_detail]:
            row = pending[key]["public"]
            try:
                detail = checked(row, private_get(f"/api/ledger/sealed?seq={row['seq']}"))
            except (OSError, ValueError, KeyError, TypeError):
                detail = None
            if detail is None:
                pending[key] = {"public": row, "status": "unverified", "last_attempt": now}
            else:
                if row["seq"] not in verified:
                    verified[row["seq"]] = detail
                    added.append(row["seq"])
                del pending[key]
        if added:
            atomic(root / LEDGER, b"".join(canon(verified[n]) + b"\n" for n in sorted(verified)))
        save(path, {"cursor": cursor, "aliases": sorted(aliases), "pending": pending, "caught_up": caught_up,
                    "checked_at": now})
    return {"cursor": cursor, "caught_up": caught_up, "added": len(added), "unverified": len(pending)}


def payments_unverified(root, digest_value, stamp=0):
    """A sealed checkout's incoming payment needs a verified join with the public ledger."""
    key = digest(digest_value)
    if not key:
        return False
    try:
        trial = read_json(root / TRIAL, {})
        tracking = read_json(root / TRACK, {})
        issued = trial.get("digest") == key
        ledger = read_verified(root)
        settlement = next((row for row in ledger.values() if row["kind"] == "settle"
                           and digest(row["data"].get("checkout_hash")) == key), None)
        pending = [row["public"] for row in tracking.get("pending", {}).values()]
        if settlement:
            return any(row["data"].get("order") == settlement["data"]["order"] for row in pending)
        if not issued:
            index = root / "checkout-index.jsonl"
            if index.is_file():
                with index.open("rb") as source:
                    source.seek(max(0, index.stat().st_size-2_000_000))
                    if source.tell():
                        source.readline()
                    for line in source:
                        row = json.loads(line)
                        if row.get("digest") == key:
                            issued = row.get("private") is True
                            stamp = row.get("ts", stamp)
                            break
        return bool(issued and (not tracking.get("caught_up") or time.time() - tracking.get("checked_at", 0) > 90
                                or any(row["kind"] == "settle" and row["ts"] >= stamp for row in pending)))
    except (OSError, ValueError, KeyError, TypeError):
        return True


def reserve_trial(root, payload, now):
    """Select one newly signed checkout. An incomplete attempt never opens a second slot."""
    try:
        policy = read_json(root / POLICY, {})
        if policy.get("mode") not in ("trial", "all") or not policy.get("enabled_at", float("inf")) <= now:
            return False
        tracking = read_json(root / TRACK, {})
        if not tracking.get("caught_up") or now - tracking.get("checked_at", 0) > 90:
            return False
        if policy["mode"] == "all":
            validated = policy.get("validated_digest")
            return bool(digest(validated) and validated == read_json(root / TRIAL, {}).get("digest"))
        with (root / "sealed-checkout-trial.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if (root / TRIAL).exists() or read_json(root / POLICY, {}) != policy:
                return False
            save(root / TRIAL, {"state": "reserved", "at": int(now), "id": payload["id"],
                                "unit": payload["unit"], "sku": payload["item"]})
        return True
    except (OSError, ValueError, KeyError, TypeError):
        return False


def record_trial(root, payload, checkout_digest):
    if payload.get("private") is not True:
        return
    path = root / TRIAL
    with (root / "sealed-checkout-trial.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        trial = read_json(path, {})
        if trial.get("state") == "reserved" and trial.get("id") == payload.get("id"):
            save(path, {**trial, "state": "issued", "digest": checkout_digest})


def run_reader(ctx, root, client_factory):
    """Read using the already joined shop token held in memory by the kit."""
    checked_token, last_probe = None, 0
    while True:
        try:
            token = ctx.get("tokens", {}).get("shop")
            shop_url = ctx.get("shop_url")
            if token and shop_url:
                with client_factory(base_url=ctx["market"], timeout=5, follow_redirects=False, trust_env=False) as client:
                    headers = {"Authorization": "Bearer " + token}
                    now = int(time.time())
                    if token != checked_token or now - last_probe >= 300:
                        probe = client.get("/api/ledger/sealed?seq=0", headers=headers)
                        save(root / AUTH, {"checked_at": now, "authorized": probe.status_code == 404,
                                          "status": probe.status_code})
                        checked_token, last_probe = token, now
                    def get(path):
                        response = client.get(path)
                        response.raise_for_status()
                        return response.json()

                    def detail(path):
                        try:
                            response = client.get(path, headers=headers)
                            if response.status_code == 200:
                                return response.json()
                        except Exception:
                            # Persist a known public sequence as unverified when its detail is unavailable.
                            return None
                        return None

                    status = sync(root, get, detail, (ctx["name"], shop_url), max_pages=5, max_detail=8)
                    verified = read_verified(root)
                    if verified:
                        catalog = read_json(root / "catalog_index.json", {}).get("items", {})
                        update_trade_events(root, catalog, verified)
                    time.sleep(15 if status["caught_up"] else 2)
                    continue
        except Exception:
            # A transport or data error keeps the previous verified data and retries. It must
            # neither expose an authenticated response nor block the shop's request thread.
            pass
        time.sleep(10)


def start_reader(mind, client_factory):
    if getattr(mind, "_r4_sealed_reader", None) is None:
        worker = threading.Thread(target=run_reader, args=(mind.ctx, mind.root / "state", client_factory),
                                  name="r4-sealed-ledger", daemon=True)
        mind._r4_sealed_reader = worker
        worker.start()


def run(args, kit):
    return {"purpose": "cryptographic settlement read and scoped release gating"}

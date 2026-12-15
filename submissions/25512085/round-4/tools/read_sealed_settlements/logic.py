"""Private settlement projections; commitment checks use the published market format."""
import hashlib
import hmac
import json
from pathlib import Path
import re

MARKET = "https://market.ourolabs.ai"
CACHE = Path("data") / "sealed-cache"
HEX64 = re.compile(r"[a-f0-9]{64}")
TX = re.compile(r"0x[a-fA-F0-9]{64}")
ID = re.compile(r"[A-Za-z0-9_.:@-]{1,128}")
SKU = re.compile(r"G[a-fA-F0-9]{8}", re.I)


def buyer_alias(buyer):
    if not isinstance(buyer, str) or not buyer or len(buyer) > 160:
        return None
    return "sealed:" + hashlib.sha256(("aquarium-settlement-buyer-v1\0" + buyer).encode()).hexdigest()[:24]


def is_sealed(row):
    data = row.get("data") if isinstance(row, dict) else None
    return (isinstance(data, dict) and row.get("kind") == "settle"
            and type(row.get("seq")) is int and row["seq"] > 0
            and isinstance(data.get("sealed"), str) and HEX64.fullmatch(data["sealed"]))


def verify_sealed(public, response):
    if not is_sealed(public) or not isinstance(response, list) or len(response) != 1:
        return None
    reveal = response[0]
    if not isinstance(reveal, dict):
        return None
    ref = public["data"]
    data, salt = reveal.get("data"), reveal.get("salt")
    if (reveal.get("seq") != public["seq"] or reveal.get("kind") != "settle"
            or not isinstance(data, dict) or not isinstance(salt, str)
            or not re.fullmatch("[a-f0-9]{32}", salt) or reveal.get("sealed") != ref["sealed"]
            or not isinstance(ref.get("shop"), str) or not ref["shop"]
            or not isinstance(ref.get("order"), str) or not ref["order"]
            or data.get("shop") != ref["shop"] or data.get("order") != ref["order"]):
        return None
    try:
        raw = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()
    except (TypeError, ValueError, RecursionError):
        return None
    if not hmac.compare_digest(hashlib.sha256(salt.encode("ascii") + raw).hexdigest(), ref["sealed"]):
        return None
    return data


def project_sealed(public, data):
    price, fee = data.get("amount"), data.get("shop_fee")
    if fee is None and not data.get("tx_hash") and data.get("market_fee") is None:
        fee = 0  # documented off-chain settlement; not a guessed on-chain fee
    obj = {"seq": public["seq"], "order": data.get("order"), "shop": data.get("shop"),
           "sku": data.get("sku"), "unit": data.get("unit"), "price": price, "shop_fee": fee,
           "buyer": buyer_alias(data.get("buyer")), "grade": data.get("grade"),
           "sealed": public["data"]["sealed"], "schema": 1}
    return obj if valid_projection(public, obj) else None


def valid_projection(public, obj):
    if not is_sealed(public) or not isinstance(obj, dict):
        return False
    ref = public["data"]
    return (
        set(obj) == {"seq", "order", "shop", "sku", "unit", "price", "shop_fee", "buyer", "grade", "sealed", "schema"}
        and obj["schema"] == 1 and obj["seq"] == public["seq"]
        and obj["order"] == ref.get("order") and isinstance(obj["order"], str) and bool(ID.fullmatch(obj["order"]))
        and obj["shop"] == ref.get("shop") and isinstance(obj["shop"], str)
        and obj["sealed"] == ref["sealed"]
        and isinstance(obj["sku"], str) and bool(SKU.fullmatch(obj["sku"]))
        and isinstance(obj["unit"], str) and bool(ID.fullmatch(obj["unit"]))
        and type(obj["price"]) is int and 0 < obj["price"] <= 10**10
        and type(obj["shop_fee"]) is int and 0 <= obj["shop_fee"] <= obj["price"]
        and isinstance(obj["buyer"], str) and bool(re.fullmatch(r"sealed:[a-f0-9]{24}", obj["buyer"]))
        and obj["grade"] in ("A", "B", "C", None)
    )


def lookup(project, row):
    if not is_sealed(row):
        return None
    path = project / CACHE / f"{row['seq']}.json"
    try:
        with path.open("rb") as f:
            raw = f.read(4097)
        doc = json.loads(raw) if len(raw) <= 4096 else None
        return doc if valid_projection(row, doc) else None
    except (ValueError, OSError, RecursionError):
        return None


def ledger_rows(doc):
    if isinstance(doc, dict):
        doc = doc.get("entries", doc.get("events", doc.get("ledger")))
    return [r for r in doc if isinstance(r, dict)] if isinstance(doc, list) else []


def own_settlements(project, doc, shop_url):
    for row in ledger_rows(doc):
        data = row.get("data")
        if row.get("kind") != "settle" or not isinstance(data, dict):
            continue
        if data.get("sealed"):
            cached = lookup(project, row)
            if cached:
                yield {**row, "data": {**data, **cached}, "basis": "actual"}
            elif data.get("shop") == shop_url:
                yield {**row, "basis": "unresolved_sealed"}
        elif shop_url and data.get("shop") == shop_url:
            yield {**row, "basis": "actual"}


def fetch_verified(row, get):
    """Caller provides a bounded GET transport with an injected shop identity."""
    if not is_sealed(row):
        return None
    return verify_sealed(row, get("/api/ledger/sealed", {"seq": row["seq"]}))


"""Trusted read-only market adapter; runner injects shop identity via kit.token."""
import os
import secrets
import httpx
import time

LEDGER = Path("data/settlement-ledger")
LIVE = LEDGER / "live"
JOURNAL = LIVE / "settlements"
URL = re.compile(r"https://[a-z0-9.-]{1,253}")
CURSOR = JOURNAL / "cursor.json"
PRIORITY_SEQ = 36932


def read_doc(path, cap=2 * 1024 * 1024):
    if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
        raise ValueError("ledger path")
    with path.open("rb") as f:
        raw = f.read(cap + 1)
    if len(raw) > cap:
        raise ValueError("ledger size")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("ledger shape")
    return value


def save(path, doc):
    tmp = path.parent / (".incoming-" + secrets.token_hex(12))
    try:
        with tmp.open("x", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def connected_history(kit, current):
    wallet = kit.address("shop").lower()
    if not re.fullmatch(r"0x[a-f0-9]{40}", wallet) or not URL.fullmatch(current):
        raise ValueError("shop identity")
    for directory in (LEDGER, LIVE, LIVE / "joins", JOURNAL):
        if not directory.is_dir() or directory.is_symlink() or getattr(directory, "is_junction", lambda: False)():
            raise ValueError("ledger not provisioned")
    joins = read_doc(LIVE / "joins" / "history.json")
    if joins.get("wallet") != wallet or joins.get("current_url") != current:
        raise ValueError("join identity")
    name = joins.get("name")
    if not isinstance(name, str) or not name:
        raise ValueError("shop name")
    urls = {current}
    seeds = sorted(LEDGER.glob("seed-*.json"))
    if not 1 <= len(seeds) <= 16:
        raise ValueError("ledger seed count")
    backlog = set()
    cursors = []
    for path in seeds:
        seed = read_doc(path)
        if seed.get("shop_wallet") != wallet or seed.get("shop_name") != name:
            continue
        urls.update(r["url"] for r in seed["join_history"]
                    if isinstance(r, dict) and isinstance(r.get("url"), str) and URL.fullmatch(r["url"]))
        backlog.update(int(k) for k, r in seed["settlements"].items()
                       if re.fullmatch(r"[1-9][0-9]{0,15}", k)
                       and r.get("status") == "pending_authenticated_read")
        cursor = seed["public_cursor"]
        if type(cursor) is int and 0 < cursor < 2**53:
            cursors.append(cursor)
    if not cursors:
        raise ValueError("no matching settlement seed")
    urls.update(v for v in joins["urls"] if isinstance(v, str) and URL.fullmatch(v))
    return wallet, urls, backlog, min(cursors)


def row_record(public, status, record=None, cost=None, refunded=False):
    return {"schema": 1, "seq": public["seq"], "ts": public.get("ts"),
            "url": public["data"]["shop"], "commitment": public["data"]["sealed"],
            "status": status, "attempted_at": int(time.time()),
            **({"sku": record["sku"], "unit": record["unit"], "price": record["price"],
                "shop_fee": record["shop_fee"], "grade": record["grade"], "unit_cost": cost,
                "margin": record["price"] - record["shop_fee"] - cost if cost is not None else None,
                "refund_recorded": refunded} if record else {})}


def apply_row(public, *, costs, refunded, get):
    seq = public["seq"]
    projection = lookup(Path.cwd(), public)
    fetched = projection is None
    if fetched:
        data = fetch_verified(public, lambda path, params: get(path, params, True))
        projection = project_sealed(public, data) if data is not None else None
    if projection is None:
        save(JOURNAL / f"{seq}.json", row_record(public, "pending_authenticated_read"))
        return False, fetched
    if fetched:
        save(CACHE / f"{seq}.json", projection)
    unit = costs.get(projection["unit"])
    cost = unit.get("cost") if isinstance(unit, dict) else None
    cost = cost if type(cost) is int and cost >= 0 else None
    save(JOURNAL / f"{seq}.json", row_record(public, "verified_cache", projection, cost,
                                            str(seq) in refunded))
    return True, fetched


def regular(get, kit, current, started):
    wallet, urls, seed_backlog, seed_cursor = connected_history(kit, current)
    try:
        control = read_doc(CURSOR)
        if control.get("wallet") != wallet:
            raise ValueError("cursor identity")
    except FileNotFoundError:
        control = {"after": seed_cursor, "pending": sorted(seed_backlog)}
    cursor = control["after"]
    pending = set(control["pending"])
    if (type(cursor) is not int or not seed_cursor <= cursor < 2**53
            or len(pending) > 2000 or any(type(s) is not int or not 0 < s < 2**53 for s in pending)):
        raise ValueError("invalid cursor")
    costs = read_doc(Path("market_input/telemetry_unit_costs.json"), 8 * 1024 * 1024)
    refunded = read_doc(Path("refunded.json"))
    from_cursor = get("/api/ledger", {"after": cursor})
    if not isinstance(from_cursor, (list, dict)):
        raise ValueError("public ledger unavailable")
    page = ledger_rows(from_cursor)
    page = [r for r in page if type(r.get("seq")) is int and cursor < r["seq"] < 2**53]
    public = {r["seq"]: r for r in page if is_sealed(r) and r["data"].get("shop") in urls}
    pending.update(public)
    if len(pending) > 2000:
        raise ValueError("pending settlement limit")
    cursor = max((r["seq"] for r in page), default=cursor)

    def write_cursor():
        save(CURSOR, {"schema": 1, "wallet": wallet, "after": cursor, "pending": sorted(pending)})

    # Commit discovered seqs before moving beyond that public page.
    write_cursor()
    # One historical page ordinarily covers the entire backlog. Fetch an
    # exact target only by its own public ledger row if it falls off that page.
    initial = sorted(pending)
    if initial and any(s not in public for s in initial):
        history = get("/api/ledger", {"after": initial[0] - 1})
        public.update({r["seq"]: r for r in ledger_rows(history) if is_sealed(r)
                       and r["seq"] in pending and r["data"].get("shop") in urls})

    def order(seq):
        try:
            prev = read_doc(JOURNAL / f"{seq}.json", 4096)
            at = prev.get("attempted_at", 0)
        except FileNotFoundError:
            at = 0
        return (at, seq != PRIORITY_SEQ, seq)

    read = cached = skipped = 0
    for seq in sorted(pending, key=order)[:5]:
        if time.monotonic() - started >= 11:
            break
        row = public.get(seq)
        if row is None:
            row = next((r for r in ledger_rows(get("/api/ledger", {"after": seq - 1}))
                        if is_sealed(r) and r["seq"] == seq and r["data"].get("shop") in urls), None)
        if row is None:
            skipped += 1
            continue
        ok, fetched = apply_row(row, costs=costs, refunded=refunded, get=get)
        read += int(fetched)
        if ok:
            cached += 1
            pending.remove(seq)
            write_cursor()
        else:
            skipped += 1
    return {"ok": True, "read": read, "cached": cached, "unverified": skipped, "pending": len(pending)}


def run(args, kit):
    if kit.testing:
        return {"ok": True, "read": 0, "cached": 0}
    if kit.market.rstrip("/") != MARKET:
        return {"ok": False, "error": "unsupported market"}
    seq = args.get("seq")
    if seq is not None and (type(seq) is not int or not 0 < seq < 2**53):
        return {"ok": False, "error": "invalid seq"}
    req_after = seq - 1 if seq else -500
    started = time.monotonic()
    cache = Path.cwd() / CACHE
    if not cache.is_dir() or cache.is_symlink() or getattr(cache, "is_junction", lambda: False)():
        return {"ok": False, "error": "private cache not provisioned"}
    known = kit.shop_url.rstrip("/") if isinstance(kit.shop_url, str) else ""
    if not known and seq is None:
        return {"ok": False, "error": "shop URL unavailable"}
    read = cached = skipped = 0
    try:
        with httpx.Client(timeout=2, follow_redirects=False, trust_env=False) as client:
            def get(path, params, authenticated=False):
                headers = {"Authorization": "Bearer " + kit.token("shop")} if authenticated else {}
                with client.stream("GET", MARKET + path, params=params, headers=headers) as resp:
                    if resp.status_code != 200:
                        return None
                    cap = 32768 if authenticated else 2 * 1024 * 1024
                    buf = bytearray()
                    for chunk in resp.iter_bytes():
                        if time.monotonic() - started >= 13:
                            raise TimeoutError("sealed refresh budget")
                        buf.extend(chunk)
                        if len(buf) > cap:
                            return None
                    return json.loads(buf)
            if seq is None:
                import msvcrt
                with (JOURNAL / "refresh.lock").open("a+b") as lock:
                    lock.seek(0)
                    try:
                        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                    except OSError:
                        return {"ok": False, "error": "settlement ledger busy"}
                    return regular(get, kit, known, started)
            ledger = ledger_rows(get("/api/ledger", {"after": req_after}))
            pending = []
            for row in reversed(ledger):
                if not is_sealed(row):
                    continue
                if (seq is not None and row["seq"] != seq) or (seq is None and row["data"].get("shop") != known):
                    continue
                if lookup(Path.cwd(), row) is not None:
                    cached += 1
                    continue
                pending.append(row)
            for row in pending[:5]:
                read += 1
                data = fetch_verified(row, lambda path, params: get(path, params, True))
                projected = project_sealed(row, data) if data is not None else None
                if projected is None:
                    skipped += 1
                    continue
                # No response body, salt, wallet, token, or real buyer name is written.
                tmp = cache / (".incoming-" + secrets.token_hex(12))
                try:
                    with tmp.open("x", encoding="utf-8") as f:
                        json.dump(projected, f, ensure_ascii=False, allow_nan=False)
                        f.flush()
                        os.fsync(f.fileno())
                    os.replace(tmp, cache / f"{row['seq']}.json")
                finally:
                    tmp.unlink(missing_ok=True)
                cached += 1
    except (OSError, ValueError, TypeError, KeyError, AttributeError, httpx.HTTPError):
        return {"ok": False, "error": "sealed read or private cache unavailable"}
    return {"ok": True, "read": read, "cached": cached, "unverified": skipped}

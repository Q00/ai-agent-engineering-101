"""Read-only market ETL. Supply/settlement evidence is not period P&L."""

from contextlib import closing
from email.utils import parsedate_to_datetime
import hashlib
import json
import math
import os
from pathlib import Path
import sqlite3
import threading
import time
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


_BASE = "https://market.ourolabs.ai/api/ledger?after="
_SHOP = "온종일마트"
_ROUND = 4
_GENESIS = "0" * 64
_PAGE_ROWS = 500
_MAX_PAGES = 12
_MAX_BYTES = 8 * 1024 * 1024
_TIMEOUT = 8
_REQUEST_GAP = 1
_MAX_ROWS = 60_000
_MAX_DB_BYTES = 32 * 1024 * 1024
_MAX_UNITS = 500
_SQLITE_MAX = (1 << 63) - 1
_APP_ID = 0x4D4A4C34
_FETCH_SLOT = threading.Lock()

_SCHEMA = """
CREATE TABLE checkpoint (
  id INTEGER PRIMARY KEY CHECK(id=1), seq INTEGER NOT NULL, hash TEXT NOT NULL,
  as_of REAL, retry_until REAL NOT NULL DEFAULT 0, next_request REAL NOT NULL DEFAULT 0,
  refund_unknown INTEGER NOT NULL DEFAULT 0
);
INSERT INTO checkpoint(id, seq, hash) VALUES (1, 0, '%s');
CREATE TABLE shops (digest TEXT PRIMARY KEY, owners INTEGER NOT NULL) WITHOUT ROWID;
CREATE TABLE orders (digest TEXT PRIMARY KEY, seq INTEGER, ts REAL) WITHOUT ROWID;
CREATE TABLE units (
  digest TEXT PRIMARY KEY, owners INTEGER NOT NULL, supply_seq INTEGER, single_total INTEGER,
  shop TEXT
) WITHOUT ROWID;
CREATE INDEX unit_shop ON units(shop) WHERE shop IS NOT NULL;
CREATE TABLE settlements (
  seq INTEGER PRIMARY KEY, ts REAL NOT NULL, shop TEXT, unit TEXT, order_id TEXT, checkout TEXT,
  sealed INTEGER NOT NULL, refund_unknown INTEGER NOT NULL, price INTEGER, fee INTEGER
);
CREATE INDEX settlement_unit ON settlements(unit);
CREATE TABLE refunds (kind TEXT, digest TEXT, PRIMARY KEY(kind, digest)) WITHOUT ROWID;
""" % _GENESIS

# Foreign rows contribute only identity digests to the conflict/join indexes;
# no foreign prices, fees, quantities, shop text, or order/unit payloads.
_OWN, _OTHER = 1, 2


def open_db(path: Path) -> sqlite3.Connection:
    """Open a dedicated DB in an existing private directory (Windows: inherit its ACL)."""
    path = Path(path)
    if path.is_symlink():
        raise ValueError("ledger database must not be a symlink")
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        fresh = False
    else:
        os.close(fd)
        fresh = True
    if os.name == "posix" and path.stat().st_mode & 0o077:
        raise PermissionError("ledger database must not be accessible to group/others")
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True, timeout=0)
    try:
        db.row_factory = sqlite3.Row
        identity = db.execute("PRAGMA application_id").fetchone()[0]
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if fresh:
            db.execute("PRAGMA page_size=4096")
            db.executescript(
                "BEGIN IMMEDIATE;" + _SCHEMA +
                f"PRAGMA application_id={_APP_ID}; PRAGMA user_version=1; COMMIT;"
            )
        elif (identity, version) != (_APP_ID, 1):
            raise ValueError("not a management ledger database")
        pages = _MAX_DB_BYTES // db.execute("PRAGMA page_size").fetchone()[0]
        if db.execute("PRAGMA page_count").fetchone()[0] > pages:
            raise ValueError("ledger database exceeds storage bound")
        db.execute(f"PRAGMA max_page_count={pages}")
        return db
    except BaseException:
        db.close()
        raise


def _digest(value):
    return hashlib.sha256(str(value).encode("utf-8")).hexdigest()


def _id(value):
    if (isinstance(value, str) and 0 < len(value) <= 2048) or _amount(value) is not None:
        return _digest(value)
    return None


def _amount(value):
    return value if type(value) is int and 0 <= value <= _SQLITE_MAX else None


def _url(value):
    if isinstance(value, str) and value.startswith(("https://", "http://")):
        return _id(value)
    return None


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True, allow_nan=False)


def _json_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate public ledger JSON key")
    return result


def _checked(row, seq, prev=None):
    public = {k: row[k] for k in ("seq", "ts", "round", "kind", "data", "prev")}
    ts = public["ts"]
    if (
        _amount(public["seq"]) != seq or (prev is not None and public["prev"] != prev)
        or type(public["prev"]) is not str or len(public["prev"]) != 64
        or type(ts) not in (int, float) or not (0 <= ts <= _SQLITE_MAX)
        or _amount(public["round"]) is None or not isinstance(public["kind"], str)
        or not isinstance(public["data"], dict)
        or _digest(_canonical(public)) != row["hash"]
    ):
        raise ValueError("invalid public ledger row")
    return row["hash"]


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _download(url, deadline):
    after = url[len(_BASE):]
    if not url.startswith(_BASE) or not (after.isascii() and after.isdecimal() and 1 <= len(after) <= 19):
        raise ValueError("invalid public ledger target")
    opener = build_opener(ProxyHandler({}), _NoRedirect())
    req = Request(url, headers={
        "Accept": "application/json", "Accept-Encoding": "identity",
        "User-Agent": "MJ-Management-Ledger/1",
    }, method="GET")
    try:
        with opener.open(req, timeout=_TIMEOUT) as response:
            if response.status != 200 or response.headers.get("Content-Encoding", "identity") != "identity":
                raise ValueError("unexpected public ledger response")
            size = response.headers.get("Content-Length")
            if size is not None and not 0 <= int(size) <= _MAX_BYTES:
                raise ValueError("public ledger response too large")
            body = bytearray()
            while True:
                if time.monotonic() >= deadline:
                    raise TimeoutError
                chunk = response.read1(min(65536, _MAX_BYTES + 1 - len(body)))
                if not chunk:
                    break
                body.extend(chunk)
                if len(body) > _MAX_BYTES:
                    raise ValueError("public ledger response too large")
            if size is not None and len(body) != int(size):
                raise ValueError("incomplete public ledger response")
        return json.loads(body, object_pairs_hook=_json_object)
    except HTTPError as exc:
        exc.close()
        raise


def _get(url):
    # The caller's wall deadline also covers DNS, headers, trickling bodies and
    # JSON decoding. A stuck worker cannot spawn additional concurrent fetches.
    if not _FETCH_SLOT.acquire(blocking=False):
        raise TimeoutError
    done = threading.Event()
    result = []
    deadline = time.monotonic() + _TIMEOUT

    def worker():
        try:
            result.append((True, _download(url, deadline)))
        except Exception as exc:
            result.append((False, exc))
        finally:
            _FETCH_SLOT.release()
            done.set()

    try:
        threading.Thread(target=worker, daemon=True).start()
    except BaseException:
        _FETCH_SLOT.release()
        raise
    if not done.wait(max(0, deadline - time.monotonic())) or not result:
        raise TimeoutError
    ok, value = result[0]
    if not ok:
        raise value
    return value


def _retry_seconds(header, stamp):
    try:
        value = (int(header) if header and header.isdecimal()
                 else parsedate_to_datetime(header).timestamp() - stamp)
        return max(1, min(2**31, math.ceil(value)))
    except (AttributeError, ValueError, TypeError, OverflowError, OSError):
        return 60


def _owner(db, table, digest):
    if digest is None:
        return 0
    row = db.execute(f"SELECT owners FROM {table} WHERE digest=?", (digest,)).fetchone()
    return row[0] if row else 0


def _supply(db, seq, data):
    if "sealed" in data:
        return
    shop = _url(data.get("shop"))
    owners = _OWN if data.get("shop") == _SHOP else _owner(db, "shops", shop)
    owners = _OWN if owners == _OWN else _OTHER
    units = data.get("units", [data.get("unit")])
    if not isinstance(units, list) or len(units) > _MAX_UNITS:
        raise ValueError("invalid public supply lot")
    qty = _amount(data.get("qty"))
    total = _amount(data.get("total"))
    single = total if owners == _OWN and qty == len(units) == 1 else None
    for unit in units:
        digest = _id(unit)
        if digest is not None:
            db.execute(
                """INSERT INTO units VALUES (?,?,?,?,?) ON CONFLICT(digest) DO UPDATE SET
                   owners=units.owners | excluded.owners | 2, supply_seq=NULL, single_total=NULL, shop=NULL""",
                (digest, owners, seq if owners == _OWN else None, single, shop if owners == _OWN else None),
            )


def _refund_flag(data):
    return any(
        value not in (False, 0, "none", "not_refunded")
        for key, value in data.items()
        if key.startswith(("refund", "reversal", "chargeback"))
    ) or ("status" in data and data["status"] not in ("settled", "complete", "completed"))


def _ingest(db, row):
    seq, ts, kind, data = row["seq"], row["ts"], row["kind"], row["data"]
    if kind == "join":
        # A buyer can share the shop URL; only explicit shop registrations
        # establish ownership, including registrations before R4.
        if row["round"] > _ROUND or data.get("role") != "shop" or "sealed" in data:
            return
        digest = _url(data.get("url", data.get("shop")))
        if digest:
            own = data.get("name") == _SHOP
            db.execute(
                """INSERT INTO shops VALUES (?,?) ON CONFLICT(digest)
                   DO UPDATE SET owners=shops.owners | excluded.owners""",
                (digest, _OWN if own else _OTHER),
            )
            if not own:
                db.execute("UPDATE units SET owners=owners | 2, supply_seq=NULL, single_total=NULL, shop=NULL"
                           " WHERE shop=?", (digest,))
        return
    if row["round"] != _ROUND:
        return
    if kind == "supply":
        _supply(db, seq, data)
    elif kind == "order":
        order = _id(data.get("order"))
        if order:
            db.execute(
                """INSERT INTO orders VALUES (?,?,?) ON CONFLICT(digest)
                   DO UPDATE SET seq=NULL, ts=NULL""",
                (order, seq, ts),
            )
    elif kind == "settle":
        sealed = "sealed" in data
        unit = None if sealed else _id(data.get("unit"))
        shop = _url(data.get("shop"))
        unit_owner = _owner(db, "units", unit)
        shop_owner = _owner(db, "shops", shop)
        if unit_owner & _OTHER or shop_owner & _OTHER or _OWN not in (unit_owner, shop_owner):
            return
        if shop is None and data.get("shop") not in (None, _SHOP):
            return
        amount = data.get("price", data.get("amount"))
        if "price" in data and "amount" in data and (
            _amount(data["price"]) is None or _amount(data["price"]) != _amount(data["amount"])
        ):
            amount = None
        db.execute(
            "INSERT INTO settlements VALUES (?,?,?,?,?,?,?,?,?,?)",
            (seq, ts, shop, unit, _id(data.get("order")), None if sealed else _id(data.get("checkout_hash")),
             sealed, _refund_flag(data), None if sealed else _amount(amount),
             None if sealed else _amount(data.get("shop_fee"))),
        )
    elif any(word in kind.lower() for word in ("refund", "revers", "chargeback")):
        keys = [(k, _id(data.get(k))) for k in ("unit", "order", "checkout_hash")]
        known = [(k, digest) for k, digest in keys if digest]
        if known:
            db.executemany("INSERT OR IGNORE INTO refunds VALUES (?,?)", known)
        elif _owner(db, "shops", _url(data.get("shop"))) != _OTHER:
            db.execute("UPDATE checkpoint SET refund_unknown=1")


def _checkpoint(db):
    return db.execute("SELECT * FROM checkpoint WHERE id=1").fetchone()


def _status(saved, state, delay=None):
    result = {"state": state, "through_seq": saved["seq"], "as_of": saved["as_of"]}
    if delay is not None:
        result["retry_after"] = max(1, math.ceil(delay))
    return result


def sync(db, *, get=None, max_pages=3, now=None) -> dict:
    """Refresh up to max_pages (1–12). Fake get(full_url) returns a decoded list.

    `now` is an epoch or an epoch-returning callable; fake get bypasses only
    the local request gap, not a persisted upstream Retry-After.
    """
    if type(max_pages) is not int or not 1 <= max_pages <= _MAX_PAGES:
        raise ValueError("max_pages out of range")
    clock = time.time if now is None else now if callable(now) else lambda: now
    saved = _checkpoint(db)
    for page_no in range(max_pages):
        if page_no and get is None:
            time.sleep(max(0, saved["next_request"] - clock()))
        try:
            db.execute("BEGIN IMMEDIATE")
        except sqlite3.Error:
            return _status(saved, "error")
        try:
            saved = _checkpoint(db)
            stamp = clock()
            until = max(saved["retry_until"], saved["next_request"] if get is None else 0)
            if stamp < until:
                db.rollback()
                return _status(saved, "backoff", until - stamp)
            seq, prev = saved["seq"], saved["hash"]
            after = max(0, seq - 1)
            try:
                page = (get or _get)(_BASE + str(after))
            except HTTPError as exc:
                if exc.code in (429, 503):
                    retry_stamp = clock()
                    delay = _retry_seconds(exc.headers.get("Retry-After") if exc.headers else None, retry_stamp)
                    db.execute("UPDATE checkpoint SET retry_until=?", (retry_stamp + delay,))
                    db.commit()
                    return _status(saved, "backoff", delay)
                raise
            if not isinstance(page, list) or len(page) > _PAGE_ROWS:
                raise ValueError("invalid public ledger page")
            complete = len(page) < _PAGE_ROWS
            if seq:
                if not page or _checked(page[0], seq, _GENESIS if seq == 1 else None) != prev:
                    raise ValueError("public ledger overlap mismatch")
                page = page[1:]
            # All derived writes, caps, and the checkpoint are one transaction.
            for row in page:
                prev = _checked(row, seq + 1, prev)
                seq += 1
                _ingest(db, row)
            if sum(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                   for table in ("shops", "orders", "units", "settlements", "refunds")) > _MAX_ROWS:
                raise ValueError("ledger row limit reached")
            stamp = clock()
            db.execute(
                "UPDATE checkpoint SET seq=?, hash=?, as_of=?, retry_until=0, next_request=?",
                (seq, prev, stamp if complete else saved["as_of"], stamp + _REQUEST_GAP),
            )
            saved = _checkpoint(db)
            db.commit()
        except Exception:
            db.rollback()
            if get is None:
                # Also pace failed attempts, without recording exception contents.
                try:
                    with db:
                        db.execute("UPDATE checkpoint SET next_request=MAX(next_request, ?)",
                                   (clock() + _REQUEST_GAP,))
                except sqlite3.Error:
                    pass
            return _status(_checkpoint(db), "error")
        if complete:
            return _status(saved, "current")
    return _status(saved, "catching_up")


_OWN_SETTLEMENTS = """
FROM settlements s
LEFT JOIN shops h ON h.digest=s.shop
LEFT JOIN units u ON u.digest=s.unit AND u.supply_seq<s.seq
LEFT JOIN orders o ON o.digest=s.order_id AND o.seq<s.seq
WHERE (COALESCE(h.owners, 0) & 2)=0
  AND NOT EXISTS (SELECT 1 FROM units bad WHERE bad.digest=s.unit AND (bad.owners & 2) != 0)
"""


def reconcile(db, costs: dict, *, limit=25) -> dict:
    """All retained R4 own settlements; costs maps full unit digests to exact ints.

    An explicit None/invalid value or disagreeing exact values blocks fallback.
    `count_costed` counts exact costs; `count_margined` also requires usable fees,
    price and refund evidence. The latest view is independently limited (0–25).
    """
    if type(limit) is not int or not 0 <= limit <= 25:
        raise ValueError("limit out of range")
    settled = costed = margined = margin_sum = 0
    latest = []
    rows = db.execute(
        """SELECT s.*, o.seq AS order_seq, o.ts AS ordered_at, u.supply_seq, u.single_total,
           (SELECT COUNT(*) FROM settlements d WHERE d.unit=s.unit) AS unit_uses,
           (SELECT refund_unknown FROM checkpoint) OR EXISTS (
             SELECT 1 FROM refunds r WHERE (r.kind='unit' AND r.digest=s.unit)
               OR (r.kind='order' AND r.digest=s.order_id)
               OR (r.kind='checkout_hash' AND r.digest=s.checkout)
           ) AS refund_risk """ + _OWN_SETTLEMENTS + " ORDER BY s.seq DESC"
    )
    for row in rows:
        settled += 1
        uid = row["unit"]
        lot = row["single_total"]
        cost = source = None
        if uid and row["unit_uses"] == 1:
            if uid in costs:
                exact = _amount(costs[uid])
                if exact is not None and lot in (None, exact):
                    cost, source = exact, "unit_evidence"
            elif lot is not None:
                cost, source = lot, "single_unit_lot"
        price, fee = row["price"], row["fee"]
        net = price - fee if price is not None and fee is not None else None
        margin = None
        if cost is not None:
            costed += 1
            if net is not None and not (row["refund_unknown"] or row["refund_risk"]):
                margin = net - cost
                margin_sum += margin
                margined += 1
        if len(latest) < limit:
            latest.append({
                "settle_seq": row["seq"], "settled_at": row["ts"], "order_seq": row["order_seq"],
                "ordered_at": row["ordered_at"], "supply_seq": row["supply_seq"], "unit_hash": uid,
                "order_hash": row["order_id"], "price": price, "fee": fee, "net": net,
                "cost": cost, "margin": margin, "cost_source": source,
            })
    return {
        "count_settled": settled, "count_costed": costed, "count_margined": margined,
        "known_margin_sum": margin_sum if margined else None, "latest": latest,
        "scope": "retained_round_4_own_settlements",
        "margin_label": "매입·판매수수료 차감 거래이익",
        "margin_caveat": "기간 손익이 아니며 환불·가스 반영을 보장하지 않음",
    }


def settled_units(db, hashes: list[str]) -> set[str]:
    """Unit-only evidence for all retained settlements, not a checkout match."""
    valid = {h for h in hashes if isinstance(h, str) and len(h) == 64
             and all(c in "0123456789abcdef" for c in h)}
    if not valid:
        return set()
    return {row[0] for row in db.execute(
        "SELECT DISTINCT s.unit " + _OWN_SETTLEMENTS + " AND s.unit IS NOT NULL"
    ) if row[0] in valid}

"""Local facts, reconciliation state and small decision-time memory queries."""

from contextlib import contextmanager
import json
from pathlib import Path
import secrets
import sqlite3


SCHEMA = """
CREATE TABLE IF NOT EXISTS observation (
    epoch TEXT NOT NULL, source TEXT NOT NULL, ref TEXT NOT NULL,
    observed_at INTEGER NOT NULL, recorded_at INTEGER NOT NULL, body TEXT NOT NULL,
    PRIMARY KEY (epoch, source, ref)
);
CREATE INDEX IF NOT EXISTS observation_lookup
    ON observation(epoch, source, recorded_at DESC, observed_at DESC);
CREATE TABLE IF NOT EXISTS operation (
    id TEXT PRIMARY KEY, epoch TEXT NOT NULL, kind TEXT NOT NULL,
    scope TEXT NOT NULL, request_ref TEXT NOT NULL, state TEXT NOT NULL,
    expires_at INTEGER NOT NULL,
    UNIQUE(epoch, kind, request_ref)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_pending_supply_per_wallet
    ON operation(scope) WHERE kind = 'supply' AND state IN ('reserved', 'pending');
CREATE INDEX IF NOT EXISTS unsigned_expiry ON operation(expires_at) WHERE state='reserved';
CREATE INDEX IF NOT EXISTS reconciliation_queue ON operation(expires_at, id) WHERE state='pending';
CREATE TABLE IF NOT EXISTS reservation (
    operation_id TEXT NOT NULL REFERENCES operation(id), unit_id TEXT NOT NULL,
    active INTEGER NOT NULL, PRIMARY KEY(operation_id, unit_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_reservation
    ON reservation(unit_id) WHERE active = 1;
CREATE TABLE IF NOT EXISTS settlement (
    operation_id TEXT PRIMARY KEY REFERENCES operation(id),
    receipt_id TEXT NOT NULL UNIQUE, cash_delta INTEGER NOT NULL, confirmed_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS offer_outcome (
    id TEXT PRIMARY KEY, epoch TEXT NOT NULL, segment TEXT NOT NULL,
    sku TEXT NOT NULL, price INTEGER NOT NULL, qty INTEGER NOT NULL,
    version TEXT NOT NULL, confirmed INTEGER NOT NULL, matured_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS offer_lookup
    ON offer_outcome(epoch, segment, sku, price, qty, matured_at);
CREATE TABLE IF NOT EXISTS active_policy (
    epoch TEXT NOT NULL, role TEXT NOT NULL, version TEXT NOT NULL,
    activated_at INTEGER NOT NULL, evidence TEXT NOT NULL,
    PRIMARY KEY(epoch, role)
);
CREATE TABLE IF NOT EXISTS work_lease (
    epoch TEXT NOT NULL, kind TEXT NOT NULL, scope TEXT NOT NULL,
    owner TEXT NOT NULL, available_at INTEGER NOT NULL,
    PRIMARY KEY(epoch, kind, scope)
);
"""


class Conflict(ValueError):
    """A retry changed its inputs or a shared resource is already occupied."""


def json_text(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


class Store:
    def __init__(self, path):
        self.path = Path(path)

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("PRAGMA journal_mode=DELETE")
            db.executescript(SCHEMA)

    @contextmanager
    def connection(self, *, write=False):
        db = sqlite3.connect(self.path, timeout=0.12, isolation_level=None)
        db.execute("PRAGMA foreign_keys=ON")
        try:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            if write:
                db.commit()
        finally:
            db.close()  # an interrupted transaction rolls back

    def observe(self, epoch, source, ref, observed_at, recorded_at, body):
        if not all((epoch, source, ref)) or not 0 <= observed_at <= recorded_at:
            raise ValueError("invalid observation")
        payload = json_text(body)
        with self.connection(write=True) as db:
            old = db.execute(
                "SELECT observed_at, body FROM observation WHERE epoch=? AND source=? AND ref=?",
                (epoch, source, ref),
            ).fetchone()
            if old is not None:
                if old != (observed_at, payload):
                    raise Conflict("observation source reused its reference")
                return False
            db.execute("INSERT INTO observation VALUES (?,?,?,?,?,?)",
                       (epoch, source, ref, observed_at, recorded_at, payload))
        return True

    def memory(self, epoch, source, as_of, max_age, limit=5):
        """Read facts that had actually arrived by the decision timestamp."""
        with self.connection() as db:
            rows = db.execute(
                """SELECT ref, observed_at, body FROM observation
                   WHERE epoch=? AND source=? AND recorded_at<=? AND observed_at>=?
                   ORDER BY observed_at DESC, recorded_at DESC, ref DESC LIMIT ?""",
                (epoch, source, as_of, as_of - max_age, max(0, min(20, limit))),
            ).fetchall()
        return [{"ref": ref, "observed_at": observed, "body": json.loads(body)}
                for ref, observed, body in rows]

    def open_operation(self, op_id, epoch, kind, scope, request_ref, expires_at, now, units=()):
        units = tuple(sorted(units))
        if (
            kind not in {"sale", "supply"} or not all((op_id, epoch, scope, request_ref))
            or not all(units) or len(set(units)) != len(units)
            or (kind == "sale" and len(units) != 1) or (kind == "supply" and units)
        ):
            raise ValueError("invalid operation")
        try:
            with self.connection(write=True) as db:
                old = db.execute(
                    "SELECT epoch, kind, scope, request_ref, expires_at, state FROM operation WHERE id=?",
                    (op_id,),
                ).fetchone()
                if old:
                    previous_units = tuple(row[0] for row in db.execute(
                        "SELECT unit_id FROM reservation WHERE operation_id=? ORDER BY unit_id", (op_id,),
                    ))
                    if old[:5] != (epoch, kind, scope, request_ref, expires_at) or units != previous_units:
                        raise Conflict("operation retry changed the request")
                    return old[-1]
                if expires_at <= now:
                    raise ValueError("operation expired")
                db.execute("INSERT INTO operation VALUES (?,?,?,?,?,?,?)",
                           (op_id, epoch, kind, scope, request_ref, "reserved", expires_at))
                db.executemany("INSERT INTO reservation VALUES (?,?,1)", ((op_id, unit) for unit in units))
        except sqlite3.IntegrityError as error:
            raise Conflict("request, stock or wallet already has an operation") from error
        return "reserved"

    def pending(self, op_id, now):
        """Persist possible external effects before calling the external system."""
        with self.connection(write=True) as db:
            row = db.execute("SELECT state, expires_at FROM operation WHERE id=?", (op_id,)).fetchone()
            if row and row[0] == "pending":
                return False  # reconcile the original instead of attempting it again
            if not row or row[0] != "reserved" or now >= row[1]:
                raise Conflict("operation unavailable")
            db.execute("UPDATE operation SET state='pending' WHERE id=?", (op_id,))
        return True

    def complete(self, op_id, receipt_id, cash_delta, confirmed_at):
        """Record an already verified receipt. Never treat buyer claims as receipts."""
        if not receipt_id or type(cash_delta) is not int or confirmed_at < 0:
            raise ValueError("invalid receipt")
        try:
            with self.connection(write=True) as db:
                old = db.execute("SELECT receipt_id, cash_delta FROM settlement WHERE operation_id=?",
                                 (op_id,)).fetchone()
                if old:
                    if old != (receipt_id, cash_delta):
                        raise Conflict("confirmed receipt changed")
                    return False
                row = db.execute("SELECT state, kind FROM operation WHERE id=?", (op_id,)).fetchone()
                if not row or row[0] != "pending" or (cash_delta < 0) != (row[1] == "supply"):
                    raise Conflict("receipt does not describe a pending operation")
                db.execute("INSERT INTO settlement VALUES (?,?,?,?)", (op_id, receipt_id, cash_delta, confirmed_at))
                db.execute("UPDATE operation SET state='settled' WHERE id=?", (op_id,))
                # Retain settled unit tombstones so stale stock cannot be reserved again.
        except sqlite3.IntegrityError as error:
            raise Conflict("receipt already belongs to another operation") from error
        return True

    def release(self, op_id, *, remote_terminal=False):
        with self.connection(write=True) as db:
            row = db.execute("SELECT state FROM operation WHERE id=?", (op_id,)).fetchone()
            if row and row[0] == "released":
                return False
            if not row or row[0] == "settled" or (row[0] == "pending" and not remote_terminal):
                raise Conflict("external effects must be reconciled before release")
            db.execute("UPDATE operation SET state='released' WHERE id=?", (op_id,))
            db.execute("UPDATE reservation SET active=0 WHERE operation_id=?", (op_id,))
        return True

    def expire_unsigned(self, now):
        """Drop only reservations that never entered the external-effects state."""
        with self.connection(write=True) as db:
            ids = db.execute(
                "SELECT id FROM operation WHERE state='reserved' AND expires_at<=? LIMIT 100",
                (now,),
            ).fetchall()
            db.executemany("UPDATE operation SET state='released' WHERE id=?", ids)
            db.executemany("UPDATE reservation SET active=0 WHERE operation_id=?", ids)
        return len(ids)

    def pending_operations(self, limit=20):
        """Identify the original operations to reconcile after a restart."""
        with self.connection() as db:
            db.row_factory = sqlite3.Row
            rows = db.execute(
                """SELECT id, epoch, kind, scope, request_ref, expires_at FROM operation
                   WHERE state='pending' ORDER BY expires_at, id LIMIT ?""",
                (max(0, min(100, limit)),),
            ).fetchall()
        return [dict(row) for row in rows]

    def reserved_units(self, units):
        with self.connection() as db:
            return self._reserved_units(db, units)

    @staticmethod
    def _reserved_units(db, units):
        supplied = tuple(dict.fromkeys(units))
        if len(supplied) > 500:
            raise ValueError("query at most 500 inventory units at a time")
        if not supplied:
            return ()
        placeholders = ",".join("?" for _ in supplied)
        rows = db.execute(
            f"SELECT unit_id FROM reservation WHERE active=1 AND unit_id IN ({placeholders})", supplied,
        ).fetchall()
        return tuple(unit for (unit,) in rows)

    def sale_evidence(self, epoch, segment, candidates, units, qty, as_of, since):
        """Read reservation and conversion evidence in one SQLite snapshot."""
        prices = tuple(dict.fromkeys(candidates))
        if not 1 <= len(prices) <= 6:
            raise ValueError("expected up to six SKU-price candidates")
        placeholders = ",".join("(?,?)" for _ in prices)
        parameters = tuple(x for pair in prices for x in pair)
        with self.connection() as db:
            db.execute("BEGIN")
            reservations = self._reserved_units(db, units)
            rows = db.execute(
                f"""WITH targets(sku, price) AS (VALUES {placeholders})
                    SELECT o.sku, o.price, sum(o.confirmed), count(*)
                    FROM targets t JOIN offer_outcome o ON t.sku=o.sku AND t.price=o.price
                    WHERE o.epoch=? AND o.segment=? AND o.qty=? AND o.matured_at BETWEEN ? AND ?
                    GROUP BY o.sku, o.price""",
                (*parameters, epoch, segment, qty, since, as_of),
            ).fetchall()
        return reservations, {(sku, price): (wins, count) for sku, price, wins, count in rows}

    def outcome(self, offer_id, epoch, segment, sku, price, qty, version, confirmed, matured_at):
        """Called after the confirmation window or after confirmed settlement."""
        if (not all((offer_id, epoch, segment, sku, version)) or type(confirmed) is not bool
                or price <= 0 or qty < 1 or matured_at < 0):
            raise ValueError("invalid offer outcome")
        values = (epoch, segment, sku, price, qty, version, int(confirmed), matured_at)
        with self.connection(write=True) as db:
            old = db.execute(
                "SELECT epoch, segment, sku, price, qty, version, confirmed, matured_at FROM offer_outcome WHERE id=?",
                (offer_id,),
            ).fetchone()
            if old is not None:
                if old != values:
                    raise Conflict("mature offer outcome changed")
                return False
            db.execute("INSERT INTO offer_outcome VALUES (?,?,?,?,?,?,?,?,?)", (offer_id, *values))
        return True

    def counts(self, epoch, segment, sku, price, qty, as_of, since):
        with self.connection() as db:
            return db.execute(
                """SELECT coalesce(sum(confirmed),0), count(*) FROM offer_outcome
                   WHERE epoch=? AND segment=? AND sku=? AND price=? AND qty=?
                     AND matured_at BETWEEN ? AND ?""",
                (epoch, segment, sku, price, qty, since, as_of),
            ).fetchone()

    def activate(self, epoch, role, expected_version, new_version, now, evidence):
        if not all((epoch, role, new_version, evidence)) or expected_version == new_version:
            raise ValueError("policy version and evidence required")
        with self.connection(write=True) as db:
            row = db.execute("SELECT version, activated_at FROM active_policy WHERE epoch=? AND role=?",
                             (epoch, role)).fetchone()
            if (row[0] if row else None) != expected_version or (row and row[1] >= now):
                raise Conflict("active policy changed")
            db.execute("INSERT OR REPLACE INTO active_policy VALUES (?,?,?,?,?)",
                       (epoch, role, new_version, now, json_text(evidence)))

    def summary(self, epoch):
        with self.connection() as db:
            states = dict(db.execute("SELECT state, count(*) FROM operation WHERE epoch=? GROUP BY state",
                                     (epoch,)))
            cash = db.execute(
                """SELECT coalesce(sum(s.cash_delta),0) FROM settlement s
                   JOIN operation o ON o.id=s.operation_id WHERE o.epoch=?""", (epoch,),
            ).fetchone()[0]
            policies = dict(db.execute("SELECT role, version FROM active_policy WHERE epoch=?", (epoch,)))
        return {"operations": states, "recorded_cash_delta": cash, "active_policies": policies}

    def claim_work(self, epoch, kind, scope, now, lease_seconds):
        """Coalesce background reads, evaluations and forge proposals across workers."""
        if kind not in {"observe", "forecast", "forge"} or not epoch or not scope or not 1 <= lease_seconds <= 300:
            raise ValueError("invalid background work lease")
        owner = secrets.token_hex(16)
        with self.connection(write=True) as db:
            changed = db.execute(
                """INSERT INTO work_lease VALUES (?,?,?,?,?)
                   ON CONFLICT(epoch,kind,scope) DO UPDATE SET
                       owner=excluded.owner, available_at=excluded.available_at
                   WHERE work_lease.available_at<=?""",
                (epoch, kind, scope, owner, now + lease_seconds, now),
            ).rowcount
        return owner if changed else None

    def finish_work(self, epoch, kind, scope, owner, now, cooldown_seconds=0):
        if not owner or not 0 <= cooldown_seconds <= 3600:
            raise ValueError("invalid work completion")
        with self.connection(write=True) as db:
            changed = db.execute(
                """UPDATE work_lease SET owner='',available_at=?
                   WHERE epoch=? AND kind=? AND scope=? AND owner=? AND available_at>?""",
                (now + cooldown_seconds, epoch, kind, scope, owner, now),
            ).rowcount
        return bool(changed)

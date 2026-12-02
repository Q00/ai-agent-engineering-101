"""Local facts, reconciliation state and small decision-time memory queries."""

from contextlib import contextmanager
import json
from pathlib import Path
import secrets
import sqlite3

from . import intent


SCHEMA_VERSION = 2
# Watchers, the dashboard and the forged tools share this file. A short wait rides out another writer's commit;
# 0.12 s turned ordinary contention into "database is locked" during restock windows.
BUSY_TIMEOUT = 1.5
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
CREATE TABLE IF NOT EXISTS negotiation_session (
    epoch TEXT NOT NULL, session TEXT NOT NULL, revision INTEGER NOT NULL, state TEXT NOT NULL,
    PRIMARY KEY(epoch, session)
);
CREATE TABLE IF NOT EXISTS negotiation_turn (
    epoch TEXT NOT NULL, session TEXT NOT NULL, event TEXT NOT NULL,
    fingerprint TEXT NOT NULL, result TEXT NOT NULL,
    PRIMARY KEY(epoch, session, event)
);
CREATE TABLE IF NOT EXISTS negotiation_settlement (
    receipt TEXT PRIMARY KEY REFERENCES settlement(receipt_id),
    epoch TEXT NOT NULL, session TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS checkout_delivery (
    operation_id TEXT PRIMARY KEY REFERENCES operation(id),
    jwt TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS feedback_invite (
    receipt TEXT PRIMARY KEY REFERENCES settlement(receipt_id),
    prepared_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS buyer_purchase (
    receipt TEXT PRIMARY KEY REFERENCES settlement(receipt_id),
    epoch TEXT NOT NULL, buyer TEXT NOT NULL, sku TEXT NOT NULL, context TEXT NOT NULL,
    confirmed_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS buyer_memory
    ON buyer_purchase(epoch, buyer, confirmed_at DESC);
CREATE TABLE IF NOT EXISTS intent_alias (
    alias TEXT PRIMARY KEY, segment TEXT NOT NULL, question TEXT NOT NULL, source TEXT NOT NULL
);
"""


class Conflict(ValueError):
    """A retry changed its inputs or a shared resource is already occupied."""


def busy_error(error):
    name = getattr(error, "sqlite_errorname", "") or ""
    return name.startswith(("SQLITE_BUSY", "SQLITE_LOCKED")) or "locked" in str(error)


def json_text(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


class Store:
    def __init__(self, path):
        self.path = Path(path)

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("PRAGMA journal_mode=DELETE")
            db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA + "\nCOMMIT;")
        with self.connection(write=True) as db:
            db.executemany("INSERT OR REPLACE INTO intent_alias VALUES (?,?,?,?)",
                           ((*seed, intent.SOURCE) for seed in intent.SEEDS))
            db.execute(f"PRAGMA user_version={SCHEMA_VERSION}")

    def initialized(self):
        with self.connection() as db:
            return db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION

    @contextmanager
    def connection(self, *, write=False):
        db = sqlite3.connect(self.path, timeout=BUSY_TIMEOUT, isolation_level=None)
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

    def observation(self, epoch, source, ref, as_of):
        with self.connection() as db:
            row = db.execute("SELECT body FROM observation WHERE epoch=? AND source=? AND ref=? AND recorded_at<=?",
                             (epoch, source, ref, as_of)).fetchone()
        return json.loads(row[0]) if row is not None else None

    def open_operation(self, op_id, epoch, kind, scope, request_ref, expires_at, now, units=()):
        units = tuple(sorted(units))
        if (
            kind not in {"sale", "supply", "refund"} or not all((op_id, epoch, scope, request_ref))
            or not all(units) or len(set(units)) != len(units)
            or (len(units) != 1 if kind == "sale" else bool(units))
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
                self._reserve(db, op_id, epoch, kind, scope, request_ref, expires_at, units)
        except sqlite3.IntegrityError as error:
            raise Conflict("request, stock or wallet already has an operation") from error
        return "reserved"

    def reserve_first_unit(self, op_id, epoch, scope, request_ref, units, expires_at, now):
        """Choose an available unit and reserve it in a single write transaction."""
        with self.connection(write=True) as db:
            self._expire_unsigned(db, now)
            old = db.execute("SELECT epoch, kind, scope, request_ref, state, expires_at FROM operation WHERE id=?",
                             (op_id,)).fetchone()
            if old:
                if old[:4] != (epoch, "sale", scope, request_ref):
                    raise Conflict("campaign checkout replay changed the request")
                unit = db.execute("SELECT unit_id FROM reservation WHERE operation_id=?", (op_id,)).fetchone()[0]
                return old[4], unit, old[5]
            # Only an unsigned reservation in flight blocks this conversation. A checkout already signed in it does
            # not, so a customer can take a second item in the same conversation.
            if op_id.startswith("direct:") and db.execute(
                """SELECT 1 FROM operation WHERE epoch=? AND scope=? AND kind='sale'
                   AND state='reserved' AND id LIKE 'direct:%' LIMIT 1""", (epoch, scope),
            ).fetchone():
                return "in_progress", None, expires_at
            if expires_at <= now:
                return "expired", None, expires_at
            occupied = set(self._reserved_units(db, units))
            unit = next((unit for unit in units if unit not in occupied), None)
            if unit is None:
                return "sold_out", None, expires_at
            self._reserve(db, op_id, epoch, "sale", scope, request_ref, expires_at, (unit,))
            return "reserved", unit, expires_at

    @staticmethod
    def _reserve(db, op_id, epoch, kind, scope, request_ref, expires_at, units):
        db.execute("INSERT INTO operation VALUES (?,?,?,?,?,?,?)",
                   (op_id, epoch, kind, scope, request_ref, "reserved", expires_at))
        db.executemany("INSERT INTO reservation VALUES (?,?,1)", ((op_id, unit) for unit in units))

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
                if not row or row[0] != "pending" or (cash_delta < 0) != (row[1] in {"supply", "refund"}):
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
            return self._expire_unsigned(db, now)

    def release_stale_sales(self, now, age):
        """Free the units of direct sale checkouts signed more than `age` seconds ago and never settled."""
        with self.connection(write=True) as db:
            ids = db.execute("""SELECT id FROM operation WHERE kind='sale' AND state='pending'
                                AND id LIKE 'direct:%' AND expires_at<=? LIMIT 100""", (now - age,)).fetchall()
            db.executemany("UPDATE operation SET state='released' WHERE id=?", ids)
            db.executemany("UPDATE reservation SET active=0 WHERE operation_id=?", ids)
            return len(ids)

    @staticmethod
    def _expire_unsigned(db, now):
        ids = db.execute("SELECT id FROM operation WHERE state='reserved' AND expires_at<=? LIMIT 100", (now,)).fetchall()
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

    def pending_stock_checkouts(self):
        """Return signed direct and campaign sales with their reserved units."""
        with self.connection() as db:
            return db.execute(
                """SELECT o.id, r.unit_id, d.jwt FROM operation o
                   JOIN checkout_delivery d ON d.operation_id=o.id
                   JOIN reservation r ON r.operation_id=o.id AND r.active=1
                   WHERE o.epoch='4' AND o.kind='sale' AND o.state='pending'
                     AND (o.id LIKE 'direct:%' OR o.id LIKE 'campaign:%')""",
            ).fetchall()

    def pending_supply_transfers(self, shop):
        """Read recorded transfers still awaiting a verified delivery."""
        with self.connection() as db:
            return db.execute(
                """SELECT o.id, a.observed_at, a.body FROM operation o
                   JOIN observation a ON a.epoch=o.epoch AND a.ref=o.id AND a.source='supply_transfer'
                   WHERE o.epoch='4' AND o.kind='supply' AND o.state='pending' AND o.scope=?""",
                (shop,),
            ).fetchall()

    def has_pending_supply(self, epoch, shop):
        return self.pending_supply_operation(epoch, shop) is not None

    def pending_supply_operation(self, epoch, shop):
        with self.connection() as db:
            row = db.execute(
                "SELECT id FROM operation WHERE epoch=? AND kind='supply' AND scope=? AND state='pending'",
                (epoch, shop),
            ).fetchone()
        return row[0] if row else None

    def operation_status(self, operation_id):
        with self.connection() as db:
            result = db.execute("SELECT state FROM operation WHERE id=?", (operation_id,)).fetchone()
        return result[0] if result else None

    def is_negotiated_sale(self, epoch, session, operation_id):
        with self.connection() as db:
            result = db.execute(
                """SELECT 1 FROM operation WHERE id=? AND epoch=? AND scope=? AND kind='sale'
                   AND EXISTS(SELECT 1 FROM negotiation_session WHERE epoch=? AND session=?)""",
                (operation_id, epoch, session, epoch, session),
            ).fetchone()
        return bool(result)

    def is_direct_stock_sale(self, epoch, session, operation_id):
        with self.connection() as db:
            row = db.execute(
                """SELECT 1 FROM operation o JOIN checkout_delivery d ON o.id=d.operation_id
                   WHERE o.id=? AND o.epoch=? AND o.scope=? AND o.kind='sale'
                   AND (o.id LIKE 'campaign:%' OR o.id LIKE 'direct:%')""",
                (operation_id, epoch, session),
            ).fetchone()
        return row is not None

    def checkout_delivery(self, operation_id):
        with self.connection() as db:
            row = db.execute(
                """SELECT d.jwt FROM checkout_delivery d JOIN operation o ON o.id=d.operation_id
                   WHERE d.operation_id=? AND o.kind='sale' AND o.state='pending'""", (operation_id,),
            ).fetchone()
        return row[0] if row else None

    def stock_checkout_for_task(self, epoch, session):
        """Find a signed stock checkout scoped to the originating A2A task."""
        with self.connection() as db:
            return db.execute(
                """SELECT o.id, o.state, r.unit_id, d.jwt FROM operation o
                   JOIN checkout_delivery d ON d.operation_id=o.id
                   JOIN reservation r ON r.operation_id=o.id
                   WHERE o.epoch=? AND o.scope=? AND o.kind='sale'
                     AND (o.id LIKE 'direct:%' OR o.id LIKE 'campaign:%')
                     AND (o.state='settled' OR (o.state='pending' AND r.active=1))
                   ORDER BY o.rowid DESC LIMIT 1""",
                (epoch, session),
            ).fetchone()

    def settled_stock_receipt(self, epoch, session):
        """Return a verified receipt only for this original stock conversation."""
        with self.connection() as db:
            row = db.execute(
                """SELECT s.receipt_id FROM operation o JOIN settlement s ON s.operation_id=o.id
                   WHERE o.epoch=? AND o.scope=? AND o.kind='sale' AND o.state='settled'
                     AND (o.id LIKE 'direct:%' OR o.id LIKE 'campaign:%')
                   ORDER BY s.confirmed_at DESC, o.rowid DESC LIMIT 1""", (epoch, session),
            ).fetchone()
        return row[0] if row else None

    def reissue_checkout_delivery(self, operation_id, previous_jwt, checkout_jwt):
        """Replace a pending sale's checkout with a freshly signed one carrying the same terms, so the settlement
        that pays the new token still reconciles to this operation."""
        if not isinstance(checkout_jwt, str) or not 1 <= len(checkout_jwt) <= 16_384:
            raise ValueError("invalid checkout payload")
        with self.connection(write=True) as db:
            row = db.execute("SELECT state, kind FROM operation WHERE id=?", (operation_id,)).fetchone()
            if row != ("pending", "sale"):
                raise Conflict("checkout requires a pending sale")
            changed = db.execute("UPDATE checkout_delivery SET jwt=? WHERE operation_id=? AND jwt=?",
                                 (checkout_jwt, operation_id, previous_jwt)).rowcount
            if changed != 1:
                raise Conflict("checkout changed since it was read")
        return True

    def save_checkout_delivery(self, operation_id, checkout_jwt):
        if not isinstance(checkout_jwt, str) or not 1 <= len(checkout_jwt) <= 16_384:
            raise ValueError("invalid checkout payload")
        with self.connection(write=True) as db:
            row = db.execute("SELECT state, kind FROM operation WHERE id=?", (operation_id,)).fetchone()
            if row != ("pending", "sale"):
                raise Conflict("checkout requires a pending sale")
            previous = db.execute("SELECT jwt FROM checkout_delivery WHERE operation_id=?", (operation_id,)).fetchone()
            if previous:
                if previous[0] != checkout_jwt:
                    raise Conflict("checkout payload changed")
                return False
            db.execute("INSERT INTO checkout_delivery VALUES (?,?)", (operation_id, checkout_jwt))
        return True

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

    def work_active(self, epoch, kind, scope, now):
        with self.connection() as db:
            return db.execute(
                "SELECT 1 FROM work_lease WHERE epoch=? AND kind=? AND scope=? AND available_at>?",
                (epoch, kind, scope, now),
            ).fetchone() is not None

    def claim_work(self, epoch, kind, scope, now, lease_seconds):
        """Coalesce background reads, evaluations and forge proposals across workers."""
        if kind not in {"observe", "forecast", "forge", "restock", "forum"} or not epoch or not scope or not 1 <= lease_seconds <= 300:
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

    def negotiation_state(self, epoch, session, event, fingerprint):
        with self.connection() as db:
            db.execute("BEGIN")
            replay = db.execute(
                "SELECT fingerprint, result FROM negotiation_turn WHERE epoch=? AND session=? AND event=?",
                (epoch, session, event),
            ).fetchone()
            revision = db.execute(
                "SELECT revision, state FROM negotiation_session WHERE epoch=? AND session=?", (epoch, session),
            ).fetchone()
        if replay and replay[0] != fingerprint:
            raise Conflict("negotiation event was reused with different input")
        return (
            revision[0] if revision else 0,
            json.loads(revision[1]) if revision else {},
            json.loads(replay[1]) if replay else None,
        )

    def intent_for(self, normalized_text):
        with self.connection() as db:
            found = db.execute(
                """SELECT segment, question, source FROM intent_alias WHERE instr(?, alias)>0
                   ORDER BY length(alias) DESC, alias LIMIT 1""",
                (normalized_text,),
            ).fetchone()
        return tuple(found) if found else None

    def save_negotiation(self, epoch, session, event, fingerprint, revision, state, result):
        try:
            with self.connection(write=True) as db:
                previous = db.execute(
                    "SELECT revision FROM negotiation_session WHERE epoch=? AND session=?", (epoch, session),
                ).fetchone()
                if (previous[0] if previous else 0) != revision:
                    raise Conflict("another turn advanced this negotiation")
                if result["action"] == "reserve_then_checkout":
                    self._reserve(db, result["operation_id"], epoch, "sale", session, result["request_ref"],
                                  result["offer"]["expires_at"], (result["checkout"]["unit"],))
                if result.get("closed_offer"):
                    offer = result["closed_offer"]
                    db.execute(
                        "INSERT INTO offer_outcome VALUES (?,?,?,?,?,?,?,?,?)",
                        (offer["id"], epoch, state["segment"], offer["sku"], offer["price"],
                         len(offer["checkouts"]), offer["policy_version"], 0, result["as_of"]),
                    )
                db.execute(
                    "INSERT OR REPLACE INTO negotiation_session VALUES (?,?,?,?)",
                    (epoch, session, revision + 1, json_text(state)),
                )
                db.execute(
                    "INSERT INTO negotiation_turn VALUES (?,?,?,?,?)",
                    (epoch, session, event, fingerprint, json_text(result)),
                )
        except sqlite3.IntegrityError as error:
            raise Conflict("the checkout unit or event was already reserved") from error

    def settle_negotiation(self, epoch, session, receipt, verified_buyer):
        """Advance only the matching reserved unit after official verified settlement."""
        with self.connection(write=True) as db:
            applied = db.execute(
                "SELECT epoch, session FROM negotiation_settlement WHERE receipt=?", (receipt,),
            ).fetchone()
            if applied:
                if applied != (epoch, session):
                    raise Conflict("receipt already belongs to another negotiation")
                return False
            row = db.execute(
                "SELECT revision, state FROM negotiation_session WHERE epoch=? AND session=?", (epoch, session),
            ).fetchone()
            if not row:
                raise Conflict("missing negotiation for receipt")
            state = json.loads(row[1])
            settled_receipts = state.get("settled_receipts", [])
            if state.get("phase") != "accepted":
                raise Conflict("no accepted checkout waiting for this receipt")
            sale = db.execute(
                """SELECT s.confirmed_at FROM settlement s JOIN operation o ON o.id=s.operation_id
                   WHERE s.receipt_id=? AND o.id=? AND o.epoch=? AND o.scope=?
                     AND o.kind='sale' AND o.state='settled'""",
                (receipt, state["active_operation"], epoch, session),
            ).fetchone()
            if not sale:
                raise Conflict("receipt did not settle the accepted checkout")
            offer = state["offer"]
            if verified_buyer:
                self._remember_purchase(db, receipt, epoch, verified_buyer, offer["sku"], state["segment"], sale[0])
            db.execute("INSERT INTO negotiation_settlement VALUES (?,?,?)", (receipt, epoch, session))
            settled_receipts.append(receipt)
            state["settled_receipts"] = settled_receipts
            matched = len(settled_receipts) == len(offer["checkouts"])
            state["phase"] = "completed" if matched else "offered"
            state.pop("active_operation", None)
            if matched:
                db.execute(
                    "INSERT INTO offer_outcome VALUES (?,?,?,?,?,?,?,?,?)",
                    (offer["id"], epoch, state["segment"], offer["sku"], offer["price"],
                     len(offer["checkouts"]), offer["policy_version"], 1, sale[0]),
                )
            db.execute("UPDATE negotiation_session SET revision=?,state=? WHERE epoch=? AND session=?",
                       (row[0] + 1, json_text(state), epoch, session))
        return True

    def remember_purchase(self, receipt, verified_buyer, sku, context):
        """Called after the adapter verifies payer and SKU against the settled sale."""
        if not all((receipt, verified_buyer, sku, context)):
            raise ValueError("complete verified purchase identity required")
        with self.connection(write=True) as db:
            sale = db.execute(
                """SELECT o.epoch, s.confirmed_at FROM settlement s JOIN operation o ON o.id=s.operation_id
                   WHERE s.receipt_id=? AND o.kind='sale' AND o.state='settled'""",
                (receipt,),
            ).fetchone()
            if not sale:
                raise Conflict("purchase requires a confirmed local sale")
            return self._remember_purchase(db, receipt, sale[0], verified_buyer, sku, context, sale[1])

    @staticmethod
    def _remember_purchase(db, receipt, epoch, verified_buyer, sku, context, confirmed_at):
        previous = db.execute(
            "SELECT buyer, sku, context FROM buyer_purchase WHERE receipt=?", (receipt,),
        ).fetchone()
        details = (verified_buyer, sku, context)
        if previous:
            if previous != details:
                raise Conflict("verified purchase changed")
            return False
        db.execute("INSERT INTO buyer_purchase VALUES (?,?,?,?,?,?)",
                   (receipt, epoch, *details, confirmed_at))
        return True

    def purchase_preferences(self, epoch, verified_buyer, now):
        if not verified_buyer:
            return ()
        with self.connection() as db:
            rows = db.execute(
                """SELECT sku, context, count(*) AS purchases FROM (
                       SELECT sku, context FROM buyer_purchase WHERE epoch=? AND buyer=?
                         AND confirmed_at BETWEEN ? AND ? ORDER BY confirmed_at DESC, receipt DESC LIMIT 32
                   ) GROUP BY sku, context ORDER BY purchases DESC, sku, context LIMIT 3""",
                (epoch, verified_buyer, max(0, now - 30 * 86_400), now),
            ).fetchall()
        return tuple((sku, context, purchases) for sku, context, purchases in rows)

    def reserve_feedback_invite(self, epoch, receipt, now):
        """Deduplicate a voluntary review draft using the settled sale's receipt."""
        with self.connection(write=True) as db:
            changed = db.execute(
                """INSERT OR IGNORE INTO feedback_invite
                   SELECT s.receipt_id, ? FROM settlement s JOIN operation o ON o.id=s.operation_id
                   WHERE o.epoch=? AND o.kind='sale' AND o.state='settled'
                     AND s.receipt_id=? AND s.confirmed_at<=?""",
                (now, epoch, receipt, now),
            ).rowcount
        return bool(changed)

"""OFFLINE SQLite reservation journal. Never submits transactions.
BEGIN IMMEDIATE serializes local writers; FULL synchronous requests disk durability.
Not an adversarial rollback/tamper-proof store. Missing DB must not be auto-recreated
by any future live integration. Constructor is explicit candidate initialization only.
"""
import contextlib
import json
import sqlite3
from refund_policy import canonical, digest, evaluate, outcome


class Ledger:
    def __init__(self, path):
        self.path = str(path)
        with self.connection() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS evidence (id TEXT PRIMARY KEY, bytes BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS requests (id TEXT PRIMARY KEY, hash TEXT NOT NULL, authority TEXT NOT NULL, amount TEXT NOT NULL, result BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY, request TEXT NOT NULL, status TEXT NOT NULL, proof BLOB);
            ''')

    @contextlib.contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=15)
        try:
            db.execute('PRAGMA synchronous=FULL')
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def propose(self, bundle, verifier=None):
        result = evaluate(bundle, verifier)
        if result['disposition'] != 'eligible_proposal':
            return result
        with self.connection() as db:
            rid = bundle['request_id']
            previous = db.execute('SELECT hash,result FROM requests WHERE id=?', (rid,)).fetchone()
            if previous:
                return json.loads(previous[1]) if previous[0] == digest(bundle) else outcome('reject', 'request_id_conflict')
            for kind in ('contract', 'receipt', 'payment', 'broken'):
                envelope = bundle[kind]
                eid = kind + ':' + envelope['id']
                raw = canonical(envelope)
                old = db.execute('SELECT bytes FROM evidence WHERE id=?', (eid,)).fetchone()
                if old and old[0] != raw:
                    return outcome('needs_review', 'immutable_source_conflict')
            p = result['proposal']
            rows = db.execute('SELECT amount,result FROM requests WHERE authority=?', (p['authority'],)).fetchall()
            # Every proposal reserves forever, including UNKNOWN and CONFIRMED; no TTL release.
            prior_limit = min([json.loads(row[1])['proposal']['eligible_total_wei'] for row in rows] + [p['eligible_total_wei']])
            if sum(int(row[0]) for row in rows) + p['value_wei'] > prior_limit:
                return outcome('needs_review', 'cumulative_limit_reserved')
            for kind in ('contract', 'receipt', 'payment', 'broken'):
                envelope = bundle[kind]
                db.execute('INSERT OR IGNORE INTO evidence VALUES (?,?)', (kind + ':' + envelope['id'], canonical(envelope)))
            db.execute('INSERT INTO requests VALUES (?,?,?,?,?)', (rid, digest(bundle), p['authority'], str(p['value_wei']), canonical(result)))
            db.execute('INSERT INTO events(request,status) VALUES (?,?)', (rid, 'PROPOSED'))
        return result

    def record_intent(self, rid, signed_intent, verifier):
        if verifier('refund_intent', signed_intent) is not True:
            raise ValueError('authentic signed intent required')
        with self.connection() as db:
            row = db.execute('SELECT result FROM requests WHERE id=?', (rid,)).fetchone()
            if not row:
                raise ValueError('unknown request')
            proposal = json.loads(row[0])['proposal']
            body = signed_intent['body']
            if body.get('request_id') != rid or not body.get('tx_hash') or any(body.get(k) != v for k, v in proposal.items()):
                raise ValueError('intent binding mismatch')
            old = db.execute("SELECT proof FROM events WHERE request=? AND status='INTENT'", (rid,)).fetchone()
            if old:
                if old[0] != canonical(signed_intent):
                    raise ValueError('intent replay conflict')
                return
            db.execute('INSERT INTO events(request,status,proof) VALUES (?,?,?)', (rid, 'INTENT', canonical(signed_intent)))

    def observe(self, rid, proof, verifier):
        with self.connection() as db:
            row = db.execute("SELECT proof FROM events WHERE request=? AND status='INTENT'", (rid,)).fetchone()
            if not row:
                raise ValueError('durable signed intent required')
            intent = json.loads(row[0])['body']
            current = db.execute('SELECT status FROM events WHERE request=? ORDER BY seq DESC LIMIT 1', (rid,)).fetchone()[0]
            status = 'UNKNOWN'
            if proof is not None:
                if verifier('refund_chain', proof) is not True:
                    raise ValueError('authentic chain proof required')
                body = proof['body']
                if any(body.get(k) != v for k, v in intent.items()):
                    raise ValueError('refund transaction binding mismatch')
                if body.get('success') is True and body.get('final') is True:
                    status = 'CONFIRMED'
            if current == 'CONFIRMED':
                status = 'CONFIRMED'
            db.execute('INSERT INTO events(request,status,proof) VALUES (?,?,?)', (rid, status, canonical(proof)))

    def status(self, rid):
        with self.connection() as db:
            row = db.execute('SELECT status FROM events WHERE request=? ORDER BY seq DESC LIMIT 1', (rid,)).fetchone()
            return row[0] if row else None

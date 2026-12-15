"""Human-authored offline append-only evidence candidate, never production tools.
SQLite serializes writers; triggers prevent ordinary UPDATE/DELETE. A trusted
external head is needed to detect whole-file rollback. No key creation/signing.
"""
import hashlib
import json
from pathlib import Path
import sqlite3
from contextlib import closing
from transaction_replay import replay, ZERO


def initialize(path):
    path=Path(path)
    # Never reset/recreate an existing empty/corrupt journal.
    with path.open('xb'):
        pass
    with closing(sqlite3.connect(path)) as db, db:
        db.execute('CREATE TABLE evidence (seq INTEGER PRIMARY KEY, previous TEXT NOT NULL, record_hash TEXT NOT NULL, metadata BLOB NOT NULL, contract_raw BLOB NOT NULL, event_raw BLOB NOT NULL)')
        db.execute("CREATE TRIGGER immutable_update BEFORE UPDATE ON evidence BEGIN SELECT RAISE(ABORT, 'append only'); END")
        db.execute("CREATE TRIGGER immutable_delete BEFORE DELETE ON evidence BEGIN SELECT RAISE(ABORT, 'append only'); END")


def append(path, *, contract, event, source_ref, unit, expected_head, key=None, reason='observed source event'):
    return _append(path, contract, event, source_ref, unit, expected_head, key, 'settled_event', reason)


def observe_unknown(path, *, source_bytes, source_ref, reason, expected_head):
    return _append(path,b'',source_bytes,source_ref,'UNMAPPED',expected_head,None,'unknown_observation',reason)


def _append(path, contract, event, source_ref, unit, expected_head, key, kind, reason):
    if not Path(path).is_file():
        raise ValueError('explicit initialization required')
    if not isinstance(contract,bytes) or not isinstance(event,bytes):
        raise ValueError('original source bytes required')
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        prior=replay(path,expected_head=expected_head,key=key)
        meta={'kind':kind,'source_ref':source_ref,'unit':unit,'reason':reason}
        encoded=json.dumps(meta,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
        for row in prior['records']:
            if row['metadata']['source_ref']==source_ref:
                if row['metadata']!=meta or row['contract_raw']!=contract or row['event_raw']!=event:
                    raise ValueError('immutable source collision')
                return expected_head
        seq=len(prior['records'])+1
        material={'seq':seq,'previous':expected_head,'metadata':meta,
                  'contract_sha256':hashlib.sha256(contract).hexdigest(),
                  'event_sha256':hashlib.sha256(event).hexdigest()}
        head=hashlib.sha256(json.dumps(material,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
        db.execute('INSERT INTO evidence VALUES (?,?,?,?,?,?)',(seq,expected_head,head,encoded,contract,event))
        # Independent oracle reads the uncommitted transaction, then commit.
        from transaction_replay import replay_rows
        rows=db.execute('SELECT seq,previous,record_hash,metadata,contract_raw,event_raw FROM evidence ORDER BY seq').fetchall()
        replay_rows(rows,expected_head=head,key=key)
        return head

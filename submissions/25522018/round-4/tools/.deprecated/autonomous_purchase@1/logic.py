import json
import os
import sqlite3

DB = 'purchase_guard.db'


def _connect():
    c = sqlite3.connect(DB, timeout=20, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA busy_timeout=20000')
    c.execute('PRAGMA journal_mode=WAL')
    c.execute('''CREATE TABLE IF NOT EXISTS purchases(
        id TEXT PRIMARY KEY, status TEXT NOT NULL, amount INTEGER NOT NULL,
        payload TEXT NOT NULL, updated INTEGER NOT NULL, sku TEXT, qty INTEGER,
        total INTEGER, quote TEXT, tx TEXT, idem TEXT UNIQUE)''')
    cols = {row[1] for row in c.execute('PRAGMA table_info(purchases)')}
    required = {'id','status','amount','payload','updated','sku','qty','total','quote','tx','idem'}
    if cols != required:
        c.close()
        raise RuntimeError('unknown purchase schema; state preserved and execution blocked')
    return c


def _blocked(reason):
    return {'ok': False, 'status': 'BLOCKED', 'error': reason, 'payment_enabled': False}


def run(args, kit):
    if not isinstance(args, dict):
        return _blocked('invalid arguments')
    try:
        c = _connect()
    except Exception as e:
        return _blocked('database unavailable: ' + str(e))
    try:
        action = args.get('action', 'status')
        if action == 'status':
            rows = c.execute('SELECT id,status,amount,sku,qty,total,quote,tx,idem FROM purchases ORDER BY updated').fetchall()
            return {'ok': True, 'status': 'READ_ONLY', 'payment_enabled': False,
                    'purchases': [dict(r) for r in rows]}
        if action != 'purchase':
            return _blocked('unsupported action')
        # This build intentionally has no payment permission and cannot execute purchases.
        return _blocked('live purchase disabled pending operator review; no payment attempted')
    finally:
        c.close()

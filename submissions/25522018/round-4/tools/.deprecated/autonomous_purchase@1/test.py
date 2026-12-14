import os
import sqlite3
import tempfile


def test(run, kit):
    old = os.getcwd()
    with tempfile.TemporaryDirectory() as d:
        os.chdir(d)
        try:
            c = sqlite3.connect('purchase_guard.db')
            c.execute('''CREATE TABLE purchases(
                id TEXT PRIMARY KEY, status TEXT NOT NULL, amount INTEGER NOT NULL,
                payload TEXT NOT NULL, updated INTEGER NOT NULL, sku TEXT, qty INTEGER,
                total INTEGER, quote TEXT, tx TEXT, idem TEXT UNIQUE)''')
            c.execute('INSERT INTO purchases VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                      ('legacy-lock','PAYING',0,'{}',1,'',1,0,None,None,None))
            c.commit(); c.close()
            status = run({'action': 'status'}, kit)
            assert status['ok'] is True
            assert status['status'] == 'READ_ONLY'
            assert status['payment_enabled'] is False
            assert status['purchases'][0]['id'] == 'legacy-lock'
            blocked = run({'action': 'purchase', 'sku': 'x', 'qty': 1}, kit)
            assert blocked['ok'] is False
            assert blocked['status'] == 'BLOCKED'
            c = sqlite3.connect('purchase_guard.db')
            row = c.execute('SELECT status FROM purchases WHERE id=?', ('legacy-lock',)).fetchone()
            c.close()
            assert row == ('PAYING',)
        finally:
            os.chdir(old)

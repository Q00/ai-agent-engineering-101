import sqlite3,time

def run(args,kit):
 if not isinstance(args,dict):return {'ok':False,'error':'invalid input'}
 try:
  db=sqlite3.connect('purchase_guard.db',timeout=10,isolation_level=None)
  try:
   db.execute('PRAGMA synchronous=FULL');db.execute('BEGIN IMMEDIATE')
   db.execute('CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY CHECK(id=1), spent INTEGER NOT NULL, pending TEXT)')
   row=db.execute('SELECT spent,pending FROM state WHERE id=1').fetchone()
   if row is None:db.execute('COMMIT');return {'ok':False,'error':'state uninitialized; independent reconciliation required; spending disabled'}
   spent,pending=row
   if type(spent)!=int or not 0<=spent<=50000:db.execute('ROLLBACK');return {'ok':False,'error':'invalid state'}
   if args.get('action')=='status':db.execute('COMMIT');return {'ok':True,'spent':spent,'pending':pending}
   db.execute('COMMIT');return {'ok':False,'error':'reservation disabled until quote validation and transaction reconciliation are implemented'}
  finally:db.close()
 except Exception:return {'ok':False,'error':'durable state unavailable; spending disabled'}

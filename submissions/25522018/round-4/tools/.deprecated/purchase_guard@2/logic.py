import sqlite3, re, time

def run(args,kit):
 if not isinstance(args,dict): return {'ok':False,'error':'invalid input'}
 try:
  db=sqlite3.connect('purchase_guard.db',timeout=15,isolation_level=None)
  try:
   db.execute('PRAGMA synchronous=FULL')
   db.execute('BEGIN IMMEDIATE')
   db.execute('CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY CHECK(id=1), spent INTEGER NOT NULL, pending TEXT)')
   db.execute('CREATE TABLE IF NOT EXISTS reservations (purchase_id TEXT PRIMARY KEY, amount INTEGER NOT NULL CHECK(amount>0 AND amount<=10000), status TEXT NOT NULL, created INTEGER NOT NULL)')
   row=db.execute('SELECT spent,pending FROM state WHERE id=1').fetchone()
   if row is None:
    db.execute('COMMIT');return {'ok':False,'error':'state uninitialized; independent reconciliation required; spending disabled'}
   spent,pending=row
   if type(spent)!=int or not 0<=spent<=50000:
    db.execute('ROLLBACK');return {'ok':False,'error':'invalid state'}
   rows=db.execute('SELECT purchase_id,amount,status FROM reservations ORDER BY created,purchase_id').fetchall()
   if any(type(a)!=int or not 1<=a<=10000 or s not in ('RESERVED','PAYING','UNKNOWN','PAID','COMPLETED') for _,a,s in rows):
    db.execute('ROLLBACK');return {'ok':False,'error':'invalid reservation state'}
   reserved=sum(a for _,a,s in rows if s!='COMPLETED')
   action=args.get('action')
   if action=='status':
    db.execute('COMMIT');return {'ok':True,'spent':spent,'reserved':reserved,'pending':pending,'reservations':rows,'payment_enabled':False}
   if action!='reserve':
    db.execute('COMMIT');return {'ok':False,'error':'unsupported action; payment disabled'}
   pid=args.get('purchase_id'); amount=args.get('amount')
   if not isinstance(pid,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',pid) or type(amount)!=int or not 1<=amount<=10000:
    db.execute('ROLLBACK');return {'ok':False,'error':'invalid reservation'}
   if pending is not None or any(s in ('PAYING','UNKNOWN','PAID') for _,_,s in rows):
    db.execute('ROLLBACK');return {'ok':False,'error':'unresolved transaction; locked'}
   if spent+reserved+amount>50000:
    db.execute('ROLLBACK');return {'ok':False,'error':'budget exceeded'}
   try: db.execute('INSERT INTO reservations VALUES(?,?,?,?)',(pid,amount,'RESERVED',int(time.time())))
   except sqlite3.IntegrityError:
    db.execute('ROLLBACK');return {'ok':False,'error':'duplicate purchase id'}
   db.execute('COMMIT');return {'ok':True,'reserved':amount,'purchase_id':pid,'payment_enabled':False,'warning':'reservation is not authorization or verified quote'}
  finally: db.close()
 except Exception:
  return {'ok':False,'error':'durable state unavailable; spending disabled'}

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
   if type(spent)!=int or not 0<=spent<=50000: raise ValueError('invalid state')
   rows=db.execute('SELECT purchase_id,amount,status FROM reservations ORDER BY created,purchase_id').fetchall()
   if any(type(a)!=int or not 1<=a<=10000 or s not in ('RESERVED','PAYING','UNKNOWN','PAID','COMPLETED') for _,a,s in rows): raise ValueError('invalid reservation state')
   reserved=sum(a for _,a,s in rows if s!='COMPLETED')
   if spent+reserved>50000: raise ValueError('invalid budget state')
   action=args.get('action')
   if action=='status':
    db.execute('COMMIT');return {'ok':True,'spent':spent,'reserved':reserved,'pending':pending,'reservations':rows,'payment_enabled':False}
   pid=args.get('purchase_id')
   if not isinstance(pid,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',pid): raise ValueError('invalid purchase id')
   if action=='reserve':
    amount=args.get('amount')
    if type(amount)!=int or not 1<=amount<=10000: raise ValueError('invalid reservation')
    if pending is not None or any(s in ('PAYING','UNKNOWN','PAID') for _,_,s in rows): raise ValueError('unresolved transaction; locked')
    if spent+reserved+amount>50000: raise ValueError('budget exceeded')
    db.execute('INSERT INTO reservations VALUES(?,?,?,?)',(pid,amount,'RESERVED',int(time.time())))
   elif action=='mark_paying':
    if pending is not None or any(s in ('PAYING','UNKNOWN','PAID') for _,_,s in rows): raise ValueError('unresolved transaction; locked')
    cur=db.execute("UPDATE reservations SET status='PAYING' WHERE purchase_id=? AND status='RESERVED'",(pid,))
    if cur.rowcount!=1: raise ValueError('reservation not eligible')
    db.execute('UPDATE state SET pending=? WHERE id=1',(pid,))
   elif action=='mark_unknown':
    if pending!=pid: raise ValueError('pending mismatch')
    cur=db.execute("UPDATE reservations SET status='UNKNOWN' WHERE purchase_id=? AND status='PAYING'",(pid,))
    if cur.rowcount!=1: raise ValueError('attempt not eligible')
   else: raise ValueError('unsupported action; payment disabled')
   db.execute('COMMIT')
   return {'ok':True,'purchase_id':pid,'state':{'reserve':'RESERVED','mark_paying':'PAYING','mark_unknown':'UNKNOWN'}[action],'payment_enabled':False,'warning':'development ledger only; no payment authorization or transaction'}
  except Exception:
   try: db.execute('ROLLBACK')
   except Exception: pass
   raise
  finally: db.close()
 except Exception:
  return {'ok':False,'error':'invalid request or durable state unavailable; spending disabled'}

import os,sys,subprocess,sqlite3,uuid

CHILD=r'''import sqlite3,sys
p,action=sys.argv[1:]
c=sqlite3.connect(p,timeout=10,isolation_level=None)
c.execute('PRAGMA busy_timeout=10000')
try:
 c.execute('BEGIN IMMEDIATE')
 row=c.execute('SELECT state FROM attempt WHERE id=1').fetchone()
 if action=='reserve':
  if row is None: c.execute("INSERT INTO attempt VALUES(1,'RESERVED')"); result='reserved'
  else: result='blocked'
 elif action=='pay':
  if row and row[0]=='RESERVED': c.execute("UPDATE attempt SET state='PAYING' WHERE id=1"); result='pay_allowed'
  else: result='blocked'
 elif action=='unknown':
  if row and row[0]=='PAYING': c.execute("UPDATE attempt SET state='UNKNOWN' WHERE id=1"); result='unknown'
  else: result='blocked'
 else: result=row[0] if row else 'empty'
 c.execute('COMMIT'); print(result)
except:
 c.execute('ROLLBACK'); raise
'''
def run(args,kit):
 if sys.platform!='win32': return {'ok':False,'error':'Windows required'}
 p=os.path.abspath('purchase_process_test.db')
 c=sqlite3.connect(p);c.execute('DROP TABLE IF EXISTS attempt');c.execute('CREATE TABLE attempt(id INTEGER PRIMARY KEY,state TEXT NOT NULL)');c.commit();c.close()
 def launch(a): return subprocess.Popen([sys.executable,'-c',CHILD,p,a],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
 def finish(q):
  out,err=q.communicate(timeout=15)
  if q.returncode: raise RuntimeError(err)
  return out.strip()
 try:
  procs=[launch('reserve') for _ in range(8)]; reservations=[finish(q) for q in procs]
  payments=[finish(q) for q in [launch('pay') for _ in range(8)]]
  unknown=finish(launch('unknown')); restart=finish(launch('status')); retry=finish(launch('pay')); reserve_again=finish(launch('reserve'))
  ok=reservations.count('reserved')==1 and reservations.count('blocked')==7 and payments.count('pay_allowed')==1 and payments.count('blocked')==7 and unknown=='unknown' and restart=='UNKNOWN' and retry=='blocked' and reserve_again=='blocked'
  return {'ok':ok,'platform':sys.platform,'reservations':reservations,'payment_attempts':payments,'unknown_transition':unknown,'restart_status':restart,'retry':retry,'new_reservation':reserve_again,'scope':'isolated SQLite state-machine model only; no real payment or production guard tested'}
 except Exception as e: return {'ok':False,'error':repr(e),'scope':'isolated model only'}

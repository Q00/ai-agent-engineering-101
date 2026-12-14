def test(run,kit):
 import os,sqlite3,concurrent.futures
 p='purchase_guard.db'
 try:
  if os.path.exists(p):os.remove(p)
  assert not run({'action':'reserve','purchase_id':'x','amount':1},kit)['ok']
  db=sqlite3.connect(p);db.execute('INSERT INTO state VALUES(1,0,NULL)');db.commit();db.close()
  assert run({'action':'reserve','purchase_id':'a','amount':10000},kit)['ok']
  assert not run({'action':'reserve','purchase_id':'a','amount':1},kit)['ok']
  with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
   out=list(ex.map(lambda _:run({'action':'reserve','purchase_id':'same','amount':10000},kit),range(4)))
  assert sum(x['ok'] for x in out)==1
  assert run({'action':'status'},kit)['reserved']==20000
  db=sqlite3.connect(p);db.execute('UPDATE state SET spent=30001');db.commit();db.close()
  assert not run({'action':'reserve','purchase_id':'b','amount':1},kit)['ok']
  db=sqlite3.connect(p);db.execute('UPDATE state SET spent=0');db.execute("UPDATE reservations SET status='UNKNOWN' WHERE purchase_id='a'");db.commit();db.close()
  assert not run({'action':'reserve','purchase_id':'b','amount':1},kit)['ok']
  assert not run({'action':'pay'},kit)['ok']
 finally:
  if os.path.exists(p):os.remove(p)

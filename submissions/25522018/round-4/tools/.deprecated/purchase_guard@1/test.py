def test(run,kit):
 import os,sqlite3
 p='purchase_guard.db'
 try:
  if os.path.exists(p):os.remove(p)
  assert not run({'action':'reserve'},kit)['ok']
  db=sqlite3.connect(p);db.execute('INSERT INTO state VALUES(1,0,NULL)');db.commit();db.close()
  assert run({'action':'status'},kit)['spent']==0
  assert not run({'action':'reserve','total':1},kit)['ok']
  db=sqlite3.connect(p);db.execute('UPDATE state SET spent=50001');db.commit();db.close()
  assert not run({'action':'status'},kit)['ok']
 finally:
  if os.path.exists(p):os.remove(p)

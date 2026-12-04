def test(run,kit):
 import os,sqlite3,concurrent.futures
 p='purchase_guard.db'
 try:
  if os.path.exists(p):os.remove(p)
  assert not run({'action':'reserve','purchase_id':'a','amount':1},kit)['ok']
  d=sqlite3.connect(p);d.execute('INSERT INTO state VALUES(1,0,NULL)');d.commit();d.close()
  assert run({'action':'reserve','purchase_id':'a','amount':10000},kit)['ok']
  assert not run({'action':'reserve','purchase_id':'a','amount':1},kit)['ok']
  with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
   results=list(ex.map(lambda _:run({'action':'mark_paying','purchase_id':'a'},kit),range(4)))
  assert sum(x['ok'] for x in results)==1
  s=run({'action':'status'},kit);assert s['pending']=='a' and s['reserved']==10000 and s['reservations'][0][2]=='PAYING' and not s['payment_enabled']
  assert not run({'action':'reserve','purchase_id':'b','amount':1},kit)['ok']
  assert run({'action':'mark_unknown','purchase_id':'a'},kit)['ok']
  assert not run({'action':'mark_paying','purchase_id':'a'},kit)['ok']
  assert not run({'action':'mark_unknown','purchase_id':'a'},kit)['ok']
  assert run({'action':'status'},kit)['reservations'][0][2]=='UNKNOWN'
  assert not run({'action':'pay','purchase_id':'a'},kit)['ok']
 finally:
  if os.path.exists(p):os.remove(p)

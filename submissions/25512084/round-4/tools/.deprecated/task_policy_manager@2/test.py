import os,shutil
def test(run,kit):
 d='data/task_policy_test'
 shutil.rmtree(d,ignore_errors=True)
 p=d+'/tp.json'
 try:
  r=run({'mode':'add','id':'a','title':'A','criteria':'c','priority':1,'_path':p},kit);assert r['ok'],r
  run({'mode':'add','id':'b','title':'B','criteria':'c','priority':2,'_path':p},kit)
  run({'mode':'add','id':'c','title':'C','criteria':'c','priority':1,'_path':p},kit)
  try:
   run({'mode':'add','id':'a','title':'dup','criteria':'x','_path':p},kit);raise AssertionError('dup allowed')
  except ValueError:pass
  run({'mode':'update','id':'b','priority':1,'next_action':'do B','_path':p},kit)
  run({'mode':'progress','id':'a','detail':'step one done long enough','_path':p},kit)
  r=run({'mode':'review','_path':p},kit)
  assert r['open_count']==3 and len(r['open'])==3,r
  assert 'history' not in r['open'][0],r['open'][0]
  r=run({'mode':'next','_path':p},kit)
  assert r['active'] and r['last']['detail'].startswith('step one'),r
  r=run({'mode':'consolidate','ids':['a','c'],'into':'b','_path':p},kit)
  assert r['merged']==2,r
  r=run({'mode':'review','_path':p},kit)
  assert r['open_count']==1 and r['open'][0]['id']=='b',r
  try:
   run({'mode':'complete','id':'b','detail':'x','_path':p},kit);raise AssertionError('weak evidence')
  except ValueError:pass
  run({'mode':'complete','id':'b','detail':'verified with ledger seq 123 and inventory API','_path':p},kit)
  r=run({'mode':'review','_path':p},kit)
  assert r['open_count']==0 and r['completed_count']>=1,r
  run({'mode':'policy','text':'no purchases until owner releases','_path':p},kit)
  assert run({'mode':'review','_path':p},kit)['policies'],'policy missing'
  r=run({'mode':'archive','ids':['nope'],'_path':p},kit)
  assert r['archived']==0,r
  import json
  assert len(json.load(open(p,encoding='utf8'))['tasks'])==3
 finally:
  shutil.rmtree(d,ignore_errors=True)

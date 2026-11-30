def test(run,kit):
 import json,time,httpx
 now=int(time.time()); ts=now-10810
 json.dump({'u':['c',ts]},open('test_policy_locks.json','w'))
 with open('test_policy_wallet.jsonl','w') as f:
  for t in range(ts-20,now+1,60):f.write(json.dumps({'wallet':'shop','ts':t,'tokrw':10})+'\n')
 class R:
  def raise_for_status(self):pass
  def json(self):return []
 old=httpx.get;httpx.get=lambda *a,**k:R()
 try:
  r=run({},kit);assert r['released']==['u'] and json.load(open('test_policy_locks.json'))=={}
 finally:httpx.get=old

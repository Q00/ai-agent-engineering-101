def test(run,kit):
 import json,time
 p='test_release_locks.json'; t=int(time.time())-11000
 json.dump({'u':['c',t],'KEEP':[1,2]},open(p,'w'))
 r=run({'unit':'u','checkout':'c','issued':t,'evidence':'ledger_no_settle_wallet_no_rise'},kit)
 assert r['removed'] and json.load(open(p))=={'KEEP':[1,2]}

import os,json

def test(run,kit):
 os.makedirs('data',exist_ok=True)
 state='data/test_order_watch.json'
 if os.path.exists(state): os.remove(state)
 with open('data/test_conversations_tick.jsonl','w',encoding='utf-8') as f:
  f.write(json.dumps({'type':'order_pending','item':'쌀 2kg','quantity':1},ensure_ascii=False)+'\n')
 r=run({},kit)
 assert r['wake'] is True and r['orders'][0]['item']=='쌀 2kg' and r['orders'][0]['quantity']==1
 assert run({},kit)['wake'] is False

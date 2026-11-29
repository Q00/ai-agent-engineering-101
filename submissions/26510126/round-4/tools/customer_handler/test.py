import json,httpx

def test(run,kit):
 response=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8); response.raise_for_status(); inventory=response.json()
 with open('test_handler_inventory.json','w') as f: json.dump(inventory,f,ensure_ascii=False)
 with open('test_checkout_locks.json','w') as f: json.dump({},f)
 class Stub:
  def raise_for_status(self): pass
  def json(self):
   with open('test_handler_inventory.json') as f: return json.load(f)
 original=httpx.get; httpx.get=lambda *a,**k: Stub()
 count=0
 try:
  with open('logs/talk.jsonl') as f:
   for line in f:
    try: row=json.loads(line)
    except ValueError: continue
    if float(row.get('ts',0))<1795867200: continue
    result=run({'text':str(row.get('text',''))},kit)
    assert not result.get('data',{}).get('checkout_jwt')
    count+=1
  print('information-only replay lines=%d checkouts=0'%count)
 finally: httpx.get=original

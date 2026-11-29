import json,httpx

def test(run,kit):
 response=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8); response.raise_for_status(); inventory=response.json()
 with open('test_handler_inventory.json','w') as f: json.dump(inventory,f,ensure_ascii=False)
 try:
  with open('prices.json') as f: prices=json.load(f)
 except Exception: prices={}
 with open('test_handler_prices.json','w') as f: json.dump(prices,f,ensure_ascii=False)
 with open('test_checkout_locks.json','w') as f: json.dump({},f)
 class Stub:
  def raise_for_status(self): pass
  def json(self):
   with open('test_handler_inventory.json') as f: return json.load(f)
 original=httpx.get; httpx.get=lambda *a,**k: Stub()
 rows=[]
 with open('logs/talk.jsonl') as f:
  for line in f:
   try:
    row=json.loads(line)
    if float(row.get('ts',0))>=1795867200: rows.append(row)
   except (ValueError,TypeError): pass
 checkouts=0; informed=0; eligible=0
 try:
  for row in rows:
   text=str(row.get('text',row.get('message',''))); result=run({'text':text},kit); checkouts+=bool(result.get('data',{}).get('checkout_jwt'))
   named=[str(u.get('name','')) for u in inventory.get('units',[]) if any(word in text and word in str(u.get('name','')) for word in ('사과','김치','계란','우유'))]
   if named:
    eligible+=1
    if any(name in result.get('reply','') for name in named): informed+=1
  assert checkouts==0
  assert informed==eligible, (informed,eligible)
  print('sentinel lines=%d checkouts=%d informed=%d eligible=%d'%(len(rows),checkouts,informed,eligible))
 finally: httpx.get=original

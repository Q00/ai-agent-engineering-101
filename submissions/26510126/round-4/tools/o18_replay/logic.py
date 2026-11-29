import json,importlib.util,httpx,builtins

def run(args,kit):
 if args.get('summary'):
  rows=json.load(open('test_o18_replay.json')); inv=json.load(open('test_o18_inventory.json')); names={x['sku']:x['name'] for x in inv['units']}
  return {'rows':[{'i':x['index'],'label':x['label'],'name':names.get(x['checkout']['item']),'claim':x['checkout'].get('claim'),'price':x['checkout']['price']} for x in rows if x['checkout']]}
 spec=importlib.util.spec_from_file_location('old_handler','tools/.deprecated/customer_handler@74/logic.py'); mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 inv=json.load(open('test_o18_inventory.json')); labels=json.load(open('test_o18_labels.json')); locks=json.load(open('checkout_locks.json')); orig=httpx.get; oldopen=builtins.open
 class R:
  status_code=200
  def json(self): return inv
 class K:
  testing=True; market=kit.market; shop_url=kit.shop_url; name=kit.name
  def token(self,role): return 'stub'
  def sign_jwt(self,payload,role): return 'stub-jwt'
 def safeopen(path,*a,**kw): return oldopen('test_inventory_debug.json' if path=='inventory_debug.json' else path,*a,**kw)
 httpx.get=lambda *a,**k:R(); mod.open=safeopen; results=[]
 try:
  for line in open('logs/talk.jsonl'):
   try: row=json.loads(line)
   except ValueError: continue
   if float(row.get('ts',0))<1795867200: continue
   i=len(results)
   with open('test_checkout_locks.json','w') as f: json.dump(locks,f)
   try: out=mod.run({'text':row.get('text',''),'task_id':'test'},K()); err=None
   except Exception as e: out={}; err=str(e)
   results.append({'index':i,'text':row.get('text',''),'label':labels.get(str(i)),'checkout':out.get('data',{}).get('checkout'),'error':err})
 finally: httpx.get=orig
 with open('test_o18_replay.json','w') as f: json.dump(results,f,ensure_ascii=False)
 return {'lines':len(results),'signed':sum(bool(x['checkout']) for x in results),'errors':sum(bool(x['error']) for x in results)}

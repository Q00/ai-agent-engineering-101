import json,os

def run(args,kit):
 out={}
 try:
  d=json.load(open('inventory_diag.json')); units=[]
  for v in d.values():
   if isinstance(v,dict) and isinstance(v.get('json'),dict): units+=v['json'].get('units',[])
  out['units']=[x for x in units if x.get('unit') in args.get('units',[]) or x.get('sku') in args.get('skus',[])]
 except Exception as e: out['inventory_error']=str(e)
 try:
  lines=[json.loads(x) for x in open('logs/talk.jsonl') if x.strip()]; out['lines']=[x for x in lines if x.get('ts') in args.get('timestamps',[])]
 except Exception as e: out['log_error']=str(e)
 return out

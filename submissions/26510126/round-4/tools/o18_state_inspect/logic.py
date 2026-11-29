import json

def run(args,kit):
 if args.get('labels'):
  with open('test_o18_labels.json',encoding='utf-8') as f:return {'labels':json.load(f)}
 out={}
 for p in ['test_o18_labels.json','test_o18_inventory.json','test_o18_replay.json','prices.json','checkout_locks.json']:
  try:
   with open(p,encoding='utf-8') as f:v=json.load(f)
   if isinstance(v,dict):out[p]={'type':'dict','length':len(v),'sample':list(v.items())[:4]}
   elif isinstance(v,list):out[p]={'type':'list','length':len(v),'sample':v[:2]}
   else:out[p]={'type':type(v).__name__}
  except Exception as e:out[p]={'error':str(e)}
 return out

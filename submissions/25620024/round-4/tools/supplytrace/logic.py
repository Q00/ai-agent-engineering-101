import json,os
def run(args,kit):
 p='data/book.jsonl'
 if not os.path.exists(p): return {'records':[]}
 with open(p,encoding='utf-8') as f:
  rows=[]
  for line in f:
   try:
    x=json.loads(line)
    if x.get('type')=='supply': rows.append(x)
   except (ValueError,TypeError): pass
 return {'records':rows[-min(max(int(args.get('limit',30)),1),100):]}

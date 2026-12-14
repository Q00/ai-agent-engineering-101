import json,os
def run(args,kit):
 out=[]
 for path in ['data/book.jsonl','data/care.json']:
  try:
   if path.endswith('jsonl'):
    with open(path,encoding='utf-8') as f:
     for line in f:
      try:
       x=json.loads(line)
       if 'refund' in str(x.get('type','')).lower(): out.append(x)
      except Exception: pass
   else:
    with open(path,encoding='utf-8') as f: out.append({'care':json.load(f)})
  except FileNotFoundError: pass
 return out[-100:]

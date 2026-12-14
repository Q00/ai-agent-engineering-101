import json
def run(args,kit):
 out=[]
 try:
  with open('data/book.jsonl',encoding='utf-8') as f:
   for line in f:
    try:
     x=json.loads(line)
     if 'refund' in str(x.get('type','')).lower(): out.append(x)
    except Exception: pass
 except FileNotFoundError: pass
 try:
  with open('data/care.json',encoding='utf-8') as f: care=json.load(f)
 except FileNotFoundError: care={}
 return {'book':out[-min(int(args.get('limit',15)),30):],'care':care}

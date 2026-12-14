import json,os

def run(args,kit):
 out={}
 for path in ['data/book.jsonl','data/care.json']:
  try:
   with open(path,encoding='utf-8') as f: lines=f.readlines()
   terms=[str(args.get(k,'')) for k in ('tx_hash','customer') if args.get(k)]
   out[path]=[line.strip() for line in lines if any(t.lower() in line.lower() for t in terms)][-30:]
  except FileNotFoundError: out[path]=[]
 return out

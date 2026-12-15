import os,json

def run(args,kit):
 out={}
 for p in ['logs/talk.jsonl','notes.md']:
  try:
   with open(p,encoding='utf-8') as f: lines=f.readlines()
   out[p]=''.join(lines[-min(int(args.get('limit',100)),500):])
  except Exception as e:out[p]=str(e)
 return out
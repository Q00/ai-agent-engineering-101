from pathlib import Path
import json
P=('logs/talk.jsonl','data/checkouts.jsonl')
def schema(x,depth=0):
 if depth<3 and isinstance(x,dict):return {k:schema(v,depth+1) for k,v in list(x.items())[:25] if k.isascii() and k.replace('_','').isalpha() and len(k)<36}
 if depth<3 and isinstance(x,list):return [schema(v,depth+1) for v in x[:1]]
 return type(x).__name__
def inspect(p):
 f=Path(p)
 if f.resolve()!=Path.cwd()/f or not f.is_file():return {'available':False}
 with f.open('rb') as h:
  if f.stat().st_size>262144:h.seek(-262144,2);h.readline()
  seen={};bad=0
  for ln in h:
   try:
    s=schema(json.loads(ln));key=json.dumps(s,sort_keys=True);seen[key]=s
   except (ValueError,UnicodeError):bad+=1
  return {'available':True,'shapes':list(seen.values())[-10:],'bad_rows':bad}
def run(args,kit):
 if args:raise ValueError('no arguments expected')
 return {p:inspect(p) for p in P}

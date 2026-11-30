import json
from pathlib import Path

def run(args,kit):
 a=args.get('since',0); b=args.get('until',10**20); out={}
 for name in ('logs/wallet.jsonl','logs/ledger.jsonl'):
  lines=Path(name).read_text().splitlines(); rows=[]
  for line in lines:
   try:
    x=json.loads(line); ts=x.get('ts',0)
    if isinstance(ts,(int,float)) and a<=ts<=b: rows.append(x)
   except (ValueError,TypeError): pass
  out[name]={'count':len(rows),'sample':rows[-5:]}
  if args.get('sample'):out[name]['raw_first']=lines[:2]
 return out

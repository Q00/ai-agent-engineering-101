import json
from pathlib import Path
def run(args,kit):
 out={}
 for f in ['checkout_locks.json','logs/ledger.jsonl','logs/wallet.jsonl']:
  p=Path(f); lines=p.read_text().splitlines(); out[f]={'count':len(lines),'first':lines[:2],'last':lines[-2:]}
 return out

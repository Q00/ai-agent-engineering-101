from pathlib import Path

def run(args,kit):
 out=[]
 for p in Path('.').rglob('*'):
  if p.is_file() and 'tools/' not in str(p) and any(s in p.name.lower() for s in ('lock','balance','ledger','wallet','settle','diag')):
   out.append({'path':str(p),'size':p.stat().st_size})
 return out[:150]

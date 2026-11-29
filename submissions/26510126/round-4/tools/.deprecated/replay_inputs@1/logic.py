import json,os

def run(args,kit):
 out={}
 for p in ['logs/talk.jsonl','prices.json','checkout_locks.json','archive/gen1-20261128/cutover.json','~/.hermes/state/round4_replay_last.json']:
  try:
   s=open(os.path.expanduser(p)).read()
   if p.endswith('talk.jsonl'):
    lines=[json.loads(x) for x in s.splitlines() if x.strip()]; out[p]={'count':len(lines),'first':lines[:2],'last':lines[-2:]}
   elif 'replay_last' in p:
    d=json.loads(s); out[p]={'right':[x for x in d.get('lines',[]) if x.get('checkout') and x.get('ok') is True]}
   else: out[p]=json.loads(s)
  except Exception as e: out[p]={'error':str(e)}
 return out

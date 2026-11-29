import json,os

def run(args,kit):
 out={}
 for p in ['logs/talk.jsonl',os.path.expanduser('~/.hermes/state/round4_replay_last.json'),'checkout_locks.json','archive/gen1-20261128/cutover.json','prices.json']:
  try:
   s=open(p).read(); out[p]={'length':len(s),'sample':s[:4000]}
  except Exception as e: out[p]={'error':str(e)}
 return out

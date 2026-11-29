import json,os

def run(args,kit):
 since=float(args.get('since',1795867200)); rows=[]
 for line in open('logs/talk.jsonl',encoding='utf8'):
  try:
   x=json.loads(line)
   if float(x.get('ts',0))>=since: rows.append(x)
  except (ValueError,TypeError): pass
 try:
  d=json.load(open(os.path.expanduser('~/.hermes/state/round4_replay_last.json'))); prior={str(x.get('ts')):x for x in d.get('lines',[])}
 except Exception: prior={}
 offset=int(args.get('offset',0)); limit=min(30,int(args.get('limit',15)))
 return {'total':len(rows),'offset':offset,'rows':[{'log':x,'prior':prior.get(str(x.get('ts')))} for x in rows[offset:offset+limit]]}

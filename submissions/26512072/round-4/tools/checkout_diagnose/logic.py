import json,httpx

def run(args,kit):
 terms=args.get('terms',['원나연','둥굴레차','checkout_matches_order','3e4023e1'])
 out={}
 for p in ['logs/talk.jsonl','notes.md']:
  try:
   with open(p,encoding='utf-8') as f: lines=f.readlines()
   out[p]=[x.strip() for x in lines if any(t.lower() in x.lower() for t in terms)][-40:]
  except Exception as e: out[p]=str(e)
 try:
  r=httpx.get(kit.market+'/entities/orders/.well-known/agent-card.json',timeout=15);out['orders_card']=r.text
 except Exception as e:out['orders_card']=str(e)
 return out
import httpx
def run(args,kit):
 if args.get('code'):
  with open('tools/.deprecated/customer_handler@74/logic.py') as f:return {'code':f.read()}
 r=httpx.get(kit.market+'/entities/clearing/.well-known/agent-card.json',timeout=10); r.raise_for_status();return {'skills':r.json().get('skills',[])}

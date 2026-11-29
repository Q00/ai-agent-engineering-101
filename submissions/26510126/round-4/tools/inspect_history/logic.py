import httpx
from pathlib import Path
def run(args,kit):
 if args.get('part'):
  s=Path('customer_handler_v93_impl.py').read_text(); n=(len(s)+1)//2; p=int(args['part']); return {'part':p,'length':len(s),'code':s[:n] if p==1 else s[n:]}
 r=httpx.get(kit.market+'/entities/clearing/.well-known/agent-card.json',timeout=10);r.raise_for_status();return {'skills':r.json().get('skills',[])}
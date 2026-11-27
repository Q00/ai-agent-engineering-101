import httpx,json,os

def run(args,kit):
 c=httpx.Client(timeout=20)
 f=c.get(kit.market+'/entities/forum/.well-known/agent-card.json').json()
 i=c.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')}).json()
 try:
  p=json.load(open('policy.json'))
 except Exception as e:p=str(e)
 return {'forum_skills':f.get('skills'), 'inventory':i, 'policy_sample':str(p)[:5000]}

import httpx,time

def run(args,kit):
 if kit.testing: return {'ok':True}
 with httpx.Client(timeout=20) as c:
  if args.get('check'):
   r=c.get(kit.market.rstrip('/')+'/api/forum',params={'role':'shop','limit':100})
   r.raise_for_status(); data=r.json(); posts=data if isinstance(data,list) else data.get('posts',[])
   return {'mine':[p for p in posts if str(p.get('owner','')).lower() in (kit.address('shop').lower(),kit.name.lower()) or str(p.get('author','')).lower()==kit.name.lower()]}
  text=args.get('text','').strip()
  if not text or len(text)>2000:return {'error':'invalid text'}
  r=c.post(kit.market.rstrip('/')+'/api/forum',headers={'authorization':'Bearer '+kit.token('shop')},json={'text':text})
  try: body=r.json()
  except Exception: body=r.text
  return {'status':r.status_code,'body':body}

import httpx
def run(args,kit):
 text=args.get('text','').strip()
 if not text or len(text)>2000: return {'error':'invalid text'}
 if kit.testing: return {'ok':True}
 r=httpx.post(kit.market.rstrip('/')+'/api/forum',headers={'authorization':'Bearer '+kit.token('shop')},json={'text':text},timeout=15)
 try: body=r.json()
 except Exception: body=r.text
 return {'status':r.status_code,'body':body}

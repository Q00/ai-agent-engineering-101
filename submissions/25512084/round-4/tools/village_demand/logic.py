import httpx

def run(args,kit):
 r=httpx.get(kit.market.rstrip('/')+'/api/village',timeout=20)
 try: body=r.json()
 except ValueError: body={'text':r.text[:2000]}
 return {'status':r.status_code,'body':body}

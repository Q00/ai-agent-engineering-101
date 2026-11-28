import httpx
def run(args,kit):
 r=httpx.get(kit.market+'/api/ledger/sealed',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
 return {'status':r.status_code,'body':r.text[:30000]}

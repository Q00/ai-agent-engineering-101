import httpx

def run(args, kit):
    text=args.get('text','')
    refs=args.get('refs',[])
    if not text or len(text)>2000:
        return {'ok':False,'error':'text required and <=2000 chars'}
    r=httpx.post(kit.market+'/api/forum',headers={'authorization':'Bearer '+kit.token('shop')},json={'text':text,'refs':refs},timeout=20)
    try: body=r.json()
    except Exception: body=r.text
    return {'status':r.status_code,'body':body}

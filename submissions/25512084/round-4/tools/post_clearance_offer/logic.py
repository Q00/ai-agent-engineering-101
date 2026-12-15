import httpx

def run(args, kit):
    text=str(args.get('text') or '').strip()
    if not text or len(text)>2000:
        return {'ok':False,'error':'text는 1~2000자여야 합니다.'}
    if kit.testing:
        return {'ok':True,'posted':False,'text':text}
    refs=args.get('refs') or []
    body={'text':text}
    if refs: body['refs']=refs[:10]
    r=httpx.post(kit.market.rstrip('/')+'/api/forum',json=body,headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
    try: data=r.json()
    except Exception: data={'detail':r.text[:300]}
    if r.status_code>=400:
        return {'ok':False,'status':r.status_code,'result':data}
    return {'ok':True,'posted':True,'result':data}

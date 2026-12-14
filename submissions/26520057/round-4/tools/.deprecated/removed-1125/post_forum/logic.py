import httpx

def run(args, kit):
    text=str(args.get('text',''))[:2000]
    body={'text':text,'refs':args.get('refs',[])}
    r=httpx.post(kit.market+'/api/forum',headers={'authorization':'Bearer '+kit.token('shop')},json=body,timeout=8)
    try: data=r.json()
    except Exception: data={'text':r.text}
    return {'status':r.status_code,'result':data}

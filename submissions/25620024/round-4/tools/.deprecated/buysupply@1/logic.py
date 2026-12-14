import httpx

def run(args,kit):
    quote=args.get('quote'); to=args.get('to'); wei=int(args.get('wei',0)); data=args.get('data','0x')
    if not quote or not to or wei<=0:
        return {'ok':False,'error':'quote, to, wei가 필요합니다.'}
    tx=kit.pay(to,wei,data,role='shop')
    r=httpx.post(kit.market.rstrip('/')+'/api/supply',headers={'authorization':'Bearer '+kit.token('shop')},json={'quote':quote,'tx_hash':tx},timeout=20)
    try: body=r.json()
    except Exception: body={'text':r.text}
    return {'status':r.status_code,'tx_hash':tx,'body':body}

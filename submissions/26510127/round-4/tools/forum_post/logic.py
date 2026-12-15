import httpx

def run(args, kit):
    text=args.get('text')
    if not isinstance(text,str) or not text:
        raise ValueError('text required')
    body={'text':text}
    if args.get('refs') is not None:
        refs=args['refs']
        if not isinstance(refs,list) or len(refs)>10 or not all(isinstance(x,int) and not isinstance(x,bool) for x in refs):
            raise ValueError('refs must be up to 10 ledger sequence integers')
        body['refs']=refs
    r=httpx.post(kit.market+'/api/forum',json=body,headers={'authorization':'Bearer '+kit.token('shop')},timeout=120)
    if r.status_code==429:
        try: wait=r.json().get('wait')
        except Exception: wait=None
        return {'ok':False,'retry_after':wait,'status':429}
    r.raise_for_status()
    return r.json()

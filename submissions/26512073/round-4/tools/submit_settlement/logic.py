import httpx

def run(args, kit):
    b=args.get('body')
    if not isinstance(b,dict) or set(b)!= {'order','checkout_jwt','checkout_mandate','payment_mandate'} or not isinstance(b['checkout_jwt'],str):
        return {'error':'invalid settlement body'}
    for key in ('checkout_mandate','payment_mandate'):
        p=b[key]
        if not isinstance(p,dict) or not isinstance(p.get('mandate'),dict) or not isinstance(p.get('sig'),str) or not p['sig']:
            return {'error':'signed buyer mandates required'}
    if kit.testing:
        return {'validated':True}
    r=httpx.post('https://market.ourolabs.ai/api/settle',json=b,headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    try: data=r.json()
    except ValueError: data=None
    return {'status':r.status_code,'data':data}

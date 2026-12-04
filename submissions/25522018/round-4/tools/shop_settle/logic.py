import httpx

def run(args,kit):
    if not isinstance(args,dict) or args.get('authorization')!='approved': return {'ok':False,'error':'explicit operator authorization required'}
    body=args.get('body')
    if not isinstance(body,dict) or set(body)!={'order','checkout_jwt','checkout_mandate','payment_mandate'}: return {'ok':False,'error':'complete settlement body required'}
    if not isinstance(body['order'],dict) or not isinstance(body['checkout_jwt'],str) or not body['checkout_jwt'].strip(): return {'ok':False,'error':'invalid order or checkout'}
    for key in ('checkout_mandate','payment_mandate'):
        m=body[key]
        if not isinstance(m,dict) or not isinstance(m.get('mandate'),dict) or not isinstance(m.get('sig'),str) or not m['sig'].strip(): return {'ok':False,'error':'invalid signed mandate'}
    try:
        r=httpx.post(kit.market+'/api/settle',json=body,headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
        try: result=r.json()
        except Exception: result=None
        if r.status_code==503: return {'ok':False,'status':503,'result':result,'error':'chain unavailable; retry exactly the same body'}
        if r.status_code!=200: return {'ok':False,'status':r.status_code,'result':result,'error':'clearing did not confirm settlement'}
        if not isinstance(result,dict) or result.get('settled') is not True: return {'ok':False,'status':200,'result':result,'error':'settlement not confirmed'}
        return {'ok':True,'status':200,'result':result}
    except Exception:
        return {'ok':False,'error':'request outcome unknown; check official ledger before retrying the identical body'}

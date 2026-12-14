import httpx

def run(args, kit):
    method=args.get('method','GET').upper(); path=args['path']; url=path if path.startswith('http') else kit.market+path
    headers={'content-type':'application/json'}
    role=args.get('role')
    if role: headers['authorization']='Bearer '+kit.token(role)
    r=httpx.request(method,url,headers=headers,json=args.get('body'),timeout=45)
    try: data=r.json()
    except Exception: data=r.text
    return {'status':r.status_code,'data':data}

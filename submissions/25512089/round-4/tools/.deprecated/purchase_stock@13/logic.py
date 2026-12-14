import httpx, json

def run(args, kit):
    s=args.get('skus')
    if isinstance(s,str): s=[s]
    if not isinstance(s,list) or len(s)!=1 or not isinstance(s[0],str) or not s[0].strip(): return {'ok':False,'error':'skus must contain exactly one SKU'}
    sku=s[0].strip(); q=args.get('qty',1)
    if not isinstance(q,int) or isinstance(q,bool) or q<1 or q>20: return {'ok':False,'error':'qty must be integer from 1 to 20'}
    h={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'}; u=kit.market+'/api/supply'
    try:
        r=httpx.post(u,headers=h,json={'sku':sku,'qty':q},timeout=180); b=r.json()
    except Exception as e: return {'ok':False,'error':'quote request failed','detail':str(e)}
    if r.status_code not in (200,402): return {'ok':False,'status':r.status_code,'response':b}
    if args.get('live') is not True: return {'ok':True,'mode':'quote','status':r.status_code,'quote':b}
    raw=args.get('owner_authorization')
    if not isinstance(raw,str) or not raw.strip(): return {'ok':False,'error':'owner authorization required'}
    try: auth=json.loads(raw)
    except Exception: return {'ok':False,'error':'owner_authorization must be JSON'}
    if not isinstance(auth,dict) or auth.get('sku')!=sku or auth.get('qty')!=q: return {'ok':False,'error':'authorization does not match SKU and qty'}
    total=b.get('total'); p=b.get('pay'); exp=args.get('expected_sale_price'); cap=auth.get('max_total')
    if not isinstance(cap,(int,float)) or isinstance(cap,bool) or cap<=0 or not isinstance(total,(int,float)) or isinstance(total,bool) or total<=0 or total>cap: return {'ok':False,'error':'total exceeds authorization','total':total,'max_total':cap}
    if not isinstance(p,dict) or not isinstance(p.get('to'),str) or p.get('wei') is None or not isinstance(p.get('data'),str) or not p.get('data'): return {'ok':False,'error':'invalid quote payment fields','quote':b}
    if not isinstance(exp,(int,float)) or isinstance(exp,bool) or exp<total*1.10: return {'ok':False,'error':'insufficient expected margin','total':total,'expected':exp}
    try:
        tx=kit.pay(p['to'],int(p['wei']),p['data'],role='shop')
        c=httpx.post(u,headers=h,json={'quote':b.get('quote'),'tx_hash':tx},timeout=180)
        return {'ok':c.status_code<300,'mode':'live','status':c.status_code,'tx_hash':tx,'result':c.json()}
    except Exception as e: return {'ok':False,'error':'payment or confirmation failed','detail':str(e)}

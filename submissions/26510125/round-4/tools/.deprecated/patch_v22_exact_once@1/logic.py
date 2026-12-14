import httpx

def run(args, kit):
    base=kit.shop_url.rstrip('/')
    p=base+'/logic.py'
    a=httpx.get(p+'?start=1&end=50',timeout=20).text
    b=httpx.get(p+'?start=51&end=93',timeout=20).text
    src=a+b
    if len(src.splitlines())!=93:
        return {'ok':False,'reason':'line_count','lines':len(src.splitlines())}
    old='if med is None:return None'
    new='if med is None:return max(1,min(cap,math.ceil(cost*.5))) if cap>0 else max(1,math.ceil(cost*.5))'
    if 'cost*.5' in src:
        return {'ok':True,'already':True}
    if src.count(old)!=1:
        return {'ok':False,'reason':'target_count','count':src.count(old)}
    out=src.replace(old,new,1)
    r=httpx.post(kit.market+'/api/forge',json={'path':'shop_agent/logic.py','content':out},timeout=30)
    return {'ok':r.status_code<300,'status':r.status_code,'lines':len(out.splitlines()),'body':r.text[:500]}

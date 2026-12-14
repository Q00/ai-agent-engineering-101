import time,httpx
def g(kit,path,auth=False):
    try:
        h={'authorization':'Bearer '+kit.token('shop')} if auth else {}
        r=httpx.get(kit.market+path,headers=h,timeout=10)
        return r.json()
    except Exception as e:
        return {'error':str(e)}
def run(args,kit):
    inv=g(kit,'/api/inventory',True)
    units=inv.get('units') or [] if isinstance(inv,dict) else []
    now=time.time(); by={}
    for u in units:
        s=by.setdefault(u.get('sku'),{'name':u.get('name'),'n':0,'grades':[],'min_hours_left':None,'cost':u.get('cost')})
        s['n']+=1; s['grades'].append(u.get('grade'))
        if u.get('expires_at'):
            h=round((float(u['expires_at'])-now)/3600,1)
            s['min_hours_left']=h if s['min_hours_left'] is None else min(s['min_hours_left'],h)
    return {'village':g(kit,'/api/village'),'restock':g(kit,'/api/restock'),'inventory':by,'inv_error':inv.get('error') if isinstance(inv,dict) else None}

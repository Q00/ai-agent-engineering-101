import os,time
from pathlib import Path
import httpx
MARK='        if budget is not None and p>budget:continue'
TAG='        # UNIT_CLEARANCE_V1'
def patch(src,key,price):
    a=src.index('def find_unit('); b=src.find('\ndef ',a+1); b=len(src) if b<0 else b
    f=src[a:b]
    if TAG in f:
        i=f.index(TAG); j=f.index(MARK,i); f=f[:i]+f[j:]
    if f.count(MARK)!=1: raise ValueError('unexpected find_unit source')
    block=TAG+'\n        if (u.get("unit"),sku,ug,u.get("expires_at")) == '+repr(key)+' and 0<left<=24*3600:\n            p=min(p,'+str(price)+')\n'
    out=src[:a]+f.replace(MARK,block+MARK,1)+src[b:]
    compile(out,'merchant_core.py','exec'); return out

def validate(u,unit,sku,grade,price,now):
    if (u.get('unit'),str(u.get('sku','')).lower(),u.get('grade'))!=(unit,sku,grade): raise ValueError('unit identity mismatch')
    e=u.get('expires_at')
    if not isinstance(e,(int,float)) or not 0<e-now<=86400: raise ValueError('not live and urgent')
    if type(price)!=int or price<=0 or price-price//100-250<=0 or price>int(u['list_price']): raise ValueError('invalid price')
    return (unit,sku,grade,e)

def run(args,kit):
    unit=args['unit']; sku=args['sku'].lower(); grade=args['grade'].upper(); price=args['price']
    h={'authorization':'Bearer '+kit.token('shop')}
    with httpx.Client(timeout=10) as c:
        r=c.get(kit.market.rstrip('/')+'/api/inventory',headers=h); r.raise_for_status(); body=r.json()
    if isinstance(body,dict) and isinstance(body.get('body'),dict): body=body['body']
    rows=body if isinstance(body,list) else next((body[k] for k in ('units','items','inventory','stock','data') if isinstance(body.get(k),list)),[])
    found=[x for x in rows if isinstance(x,dict) and x.get('unit')==unit]
    if len(found)!=1: return {'ok':False,'error':'unit not uniquely found'}
    key=validate(found[0],unit,sku,grade,price,time.time())
    p=Path('data/merchant_core.py'); src=p.read_text(); new=patch(src,key,price)
    apply=args.get('apply') is True
    if apply and new!=src:
        p.with_name(p.name+'.bak_unit_clearance').write_text(src)
        t=p.with_name(p.name+'.tmp_unit_clearance');t.write_text(new);os.replace(t,p)
    return {'ok':True,'changed':new!=src,'applied':apply,'unit':unit,'sku':sku,'grade':grade,'price':price,'expires_at':key[3]}

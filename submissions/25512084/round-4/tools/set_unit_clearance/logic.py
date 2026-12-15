import ast,math,os,re,time
from pathlib import Path
import httpx
MARK='        if budget is not None and p>budget:continue'
TAG='        # UNIT_CLEARANCE_V1'
RULE=re.compile(r'(?m)^        # UNIT_CLEARANCE_V1\n        if \(u\.get\("unit"\),sku,ug,u\.get\("expires_at"\)\) == (\([^\n]+\)) and 0<left<=24\*3600:\n            p=min\(p,([0-9]+)\)\n')
def block(k,p):
    return TAG+'\n        if (u.get("unit"),sku,ug,u.get("expires_at")) == '+repr(k)+' and 0<left<=24*3600:\n            p=min(p,'+str(p)+')\n'
def patch(src,key,price,now):
    a=src.index('def find_unit('); b=src.find('\ndef ',a+1); b=len(src) if b<0 else b
    f=src[a:b]; hits=list(RULE.finditer(f))
    if src.count(TAG)!=len(hits) or f.count(MARK)!=1: raise ValueError('unexpected find_unit source')
    if hits and (hits[-1].end()!=f.index(MARK) or any(x.end()!=y.start() for x,y in zip(hits,hits[1:]))): raise ValueError('nonconsecutive rules')
    seen=set(); keep=[]
    for h in hits:
        k=ast.literal_eval(h[1]); p=int(h[2])
        if not isinstance(k,tuple) or len(k)!=4 or not all(isinstance(s,str) and s for s in k[:3]) or type(k[3]) not in (int,float) or not math.isfinite(k[3]) or p-p//100-250<=0: raise ValueError('invalid existing rule')
        if k[0] in seen: raise ValueError('duplicate clearance unit')
        seen.add(k[0])
        if k[0]!=key[0] and k[3]>now: keep.append((k,p))
    keep.append((key,price)); replacement=''.join(block(k,p) for k,p in sorted(keep))
    f=RULE.sub('',f).replace(MARK,replacement+MARK,1)
    out=src[:a]+f+src[b:]; compile(out,'merchant_core.py','exec'); return out,len(keep)
def validate(u,unit,sku,grade,price,now):
    if (u.get('unit'),str(u.get('sku','')).lower(),u.get('grade'))!=(unit,sku,grade): raise ValueError('unit identity mismatch')
    e=u.get('expires_at')
    if type(e) not in (int,float) or not 0<e-now<=86400: raise ValueError('not live and urgent')
    if type(price)!=int or price<=0 or price-price//100-250<=0 or price>int(u['list_price']): raise ValueError('invalid price')
    return (unit,sku,grade,e)
def run(args,kit):
    try:
        unit=args['unit']; sku=args['sku'].lower(); grade=args['grade'].upper(); price=args['price']
        h={'authorization':'Bearer '+kit.token('shop')}
        with httpx.Client(timeout=10) as c:
            r=c.get(kit.market.rstrip('/')+'/api/inventory',headers=h); r.raise_for_status(); body=r.json()
        if isinstance(body,dict) and isinstance(body.get('body'),dict): body=body['body']
        rows=body if isinstance(body,list) else next((body[k] for k in ('units','items','inventory','stock','data') if isinstance(body.get(k),list)),[])
        found=[x for x in rows if isinstance(x,dict) and x.get('unit')==unit]
        if len(found)!=1: raise ValueError('unit not uniquely found')
        now=time.time(); key=validate(found[0],unit,sku,grade,price,now)
        p=Path('data/merchant_core.py'); src=p.read_text(); new,count=patch(src,key,price,now)
        apply=args.get('apply') is True and not kit.testing
        if apply and new!=src:
            p.with_name(p.name+'.bak_unit_clearance').write_text(src)
            t=p.with_name(p.name+'.tmp_unit_clearance'); t.write_text(new); os.replace(t,p)
        return {'ok':True,'changed':new!=src,'applied':apply,'rules':count,'unit':unit,'sku':sku,'grade':grade,'price':price,'expires_at':key[3]}
    except (KeyError,ValueError,TypeError,OSError,SyntaxError,httpx.HTTPError) as e: return {'ok':False,'error':str(e)[:180],'applied':False}

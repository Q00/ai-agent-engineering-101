import re,time,ast,httpx
from pathlib import Path
P=Path('data/merchant_v59.py')
BOUNDS={'g78043c87':(6508,7900),'g02f9f99c':(4700,8400),'g08f8a849':(1000,20900)}

def span(src,name):
    i=src.index(name+'=')
    j=src.index('{',i)
    d=0;k=j
    while k<len(src):
        c=src[k]
        if c=='{':d+=1
        elif c=='}':
            d-=1
            if d==0:return j,k+1
        k+=1
    raise ValueError('unmatched '+name)

def net(p):return int(p)-int(p)//100-210

def run(args,kit):
    caps=args.get('caps') or []
    now=time.time()
    h={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers=h,timeout=20)
    inv=r.json()
    units=[]
    def walk(x):
        if isinstance(x,list):
            for y in x:walk(y)
        elif isinstance(x,dict):
            if 'sku' in x and 'expires_at' in x:units.append(x)
            else:
                for v in x.values():walk(v)
    walk(inv)
    def live(u):
        e=u.get('expires_at')
        if e is None:return True
        try:return float(e)>now
        except (TypeError,ValueError):return False
    liveunits=[u for u in units if live(u)]
    src=P.read_text(encoding='utf8')
    a,b=span(src,'GRADE_CAP')
    cur=ast.literal_eval(src[a:b])
    applied=[];skipped=[]
    for c in caps:
        try:
            sku=str(c['sku']).lower();grade=str(c['grade']).lower();price=int(c['price'])
        except Exception:
            skipped.append({'cap':c,'reason':'bad args'});continue
        if net(price)<=0:
            skipped.append({'cap':c,'reason':'nonpositive net'});continue
        lo,hi=BOUNDS.get(sku,(1,10**9))
        if not(lo<=price<=hi):
            skipped.append({'cap':c,'reason':'out of bounds'});continue
        match=[u for u in liveunits if str(u.get('sku','')).lower()==sku and str(u.get('grade','')).lower()==grade]
        if not match:
            skipped.append({'cap':c,'reason':'no live inventory'});continue
        lp=min(int(u.get('list_price',u.get('price',0)) or 0) for u in match)
        if lp and price>lp:
            skipped.append({'cap':c,'reason':'above list price'});continue
        cur[(sku,grade)]=price
        applied.append({'sku':sku,'grade':grade,'price':price})
    if applied:
        src=src[:a]+repr(cur)+src[b:]
        compile(src,str(P),'exec')
        P.write_text(src,encoding='utf8')
    return {'applied':applied,'skipped':skipped,'total':len(cur)}

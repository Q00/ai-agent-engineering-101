import re,time,ast,httpx
from pathlib import Path
P=Path('data/merchant_v59.py')
BOUNDS={'g78043c87':(6508,7900),'g02f9f99c':(4700,8400),'g08f8a849':(1000,20900)}
OLD="if s in CAP:p=min(p,CAP[s])"
NEW="if (s,ug) in GRADE_CAP:p=min(p,GRADE_CAP[(s,ug)])\n        elif s in CAP:p=min(p,CAP[s])"
FLOOR="if not urgent and cost and net(p)<cost:continue"
RELAX="if not urgent and cost and net(p)<cost and (s,ug) not in GRADE_CAP:continue"


def rows(x):
    if isinstance(x,list):
        return x
    if isinstance(x,dict):
        for k in ('units','items','inventory','stock','products','data','body'):
            if k in x:
                r=rows(x[k])
                if r is not None:
                    return r
    return None


def live(u,now):
    if 'expires_at' not in u:
        return False
    if u['expires_at'] is None:
        return True
    try:
        return float(u['expires_at'])>now
    except (TypeError,ValueError):
        return False


def patch(src):
    if OLD in src and 'GRADE_CAP=' not in src:
        src=src.replace(OLD,NEW,1)
        pos=src.index('\n',src.index('CAP='))
        src=src[:pos]+'\nGRADE_CAP={} '+src[pos:]
    if NEW not in src:
        raise ValueError('unexpected pricing implementation')
    if FLOOR in src:
        src=src.replace(FLOOR,RELAX,1)
    elif RELAX not in src:
        raise ValueError('unexpected cost floor')
    return src


def apply(src,caps,units,now):
    src=patch(src)
    m=re.search(r'^GRADE_CAP=(\{[^\n]*\})\s*$',src,re.M)
    if not m:
        raise ValueError('grade prices missing')
    cur=ast.literal_eval(m.group(1))
    applied=[];skipped=[]
    for c in caps:
        try:
            sku=str(c['sku']).lower();grade=str(c['grade']).upper();price=c['price']
        except (KeyError,TypeError):
            skipped.append({'in':c,'why':'shape'});continue
        if not re.fullmatch(r'g[0-9a-f]{8}',sku):
            skipped.append({'sku':sku,'why':'sku'});continue
        if grade not in ('A','B','C'):
            skipped.append({'sku':sku,'why':'grade'});continue
        if isinstance(price,bool) or not isinstance(price,int) or price<1:
            skipped.append({'sku':sku,'why':'price'});continue
        if price-price//100-210<=0:
            skipped.append({'sku':sku,'grade':grade,'why':'no_recovery'});continue
        if sku in BOUNDS and not BOUNDS[sku][0]<=price<=BOUNDS[sku][1]:
            skipped.append({'sku':sku,'grade':grade,'why':'bounds'});continue
        match=[u for u in units if str(u.get('sku','')).lower()==sku and str(u.get('grade','')).upper()==grade and live(u,now)]
        if not match:
            skipped.append({'sku':sku,'grade':grade,'why':'no_live_inventory'});continue
        lp=[u.get('list_price') for u in match if isinstance(u.get('list_price'),(int,float))]
        if lp and price>min(lp):
            skipped.append({'sku':sku,'grade':grade,'why':'above_list'});continue
        cur[(sku,grade)]=price
        applied.append({'sku':sku,'grade':grade,'price':price})
    src=src[:m.start(1)]+repr(cur)+src[m.end(1):]
    compile(src,str(P),'exec')
    return src,applied,skipped


def run(args,kit):
    caps=args.get('caps') or []
    if not isinstance(caps,list) or not caps:
        raise ValueError('caps required')
    with httpx.Client(timeout=15) as c:
        r=c.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')})
        r.raise_for_status();units=rows(r.json())
    if units is None:
        raise ValueError('unknown inventory schema')
    src=P.read_text(encoding='utf8')
    new,applied,skipped=apply(src,caps,units,time.time())
    if not applied:
        return {'ok':False,'applied':[],'skipped':skipped}
    if not kit.testing and new!=src:
        P.write_text(new,encoding='utf8')
    return {'ok':True,'applied':applied,'skipped':skipped,'changed':new!=src}

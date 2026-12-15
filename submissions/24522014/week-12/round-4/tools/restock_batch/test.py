import types, time

def test(run, kit):
    g=run.__globals__
    keep={k:g[k] for k in ('httpx','_load','_save')}
    C={}
    class R:
        def __init__(s,c,j): s.status_code=c; s._j=j
        def json(s): return s._j
    class H:
        def get(s,u,**k):
            if u.endswith('/api/restock'): return R(200,{'open':C['open'],'opens_at':1,'closes_at':time.time()+3600})
            if u.endswith('/api/inventory'): return R(200,{'units':C['inv']})
            return R(200,{'market_address':'M','credit_wei':1})
        def post(s,u,**k):
            if 'quote' in k.get('json',{}): return R(200,{})
            return R(402,C['qs'].pop(0) if C.get('qs') else C['q'])
    pays=[]
    kk=types.SimpleNamespace(market='m',token=lambda r:'t',pay=lambda to,wei,data,role='shop': (pays.append(wei),'0x'+'0'*64)[1])
    now=time.time()
    base=lambda **o: dict({'sku':'a','kind':'food','cost':5000,'expires_at':now+13*3600},**o)
    cases=[(base(),{},[],{},True,1),(base(kind='goods'),{},[],{},True,0),(base(cost=40000),{},[],{},True,0),(base(expires_at=now+11*3600),{},[],{},True,0),(base(),{'pay':{'to':'X','wei':5000,'data':'0x'}},[],{},True,0),(base(),{'pay':{'to':'M','wei':4000,'data':'0x'}},[],{},True,0),(base(cost=6000),{},[],{'1':{'spent':95000,'bought':[]}},True,0),(base(cost=3000),{},[base(sku='z',cost=598000)],{},True,0),(base(),{},[],{},False,0)]
    res=[]
    try:
        for u,qo,inv,lg,op,exp in cases:
            pays.clear()
            C.update(open=op,inv=inv,q=dict({'quote':'q','total':u['cost'],'units':[u],'pay':{'to':'M','wei':u['cost'],'data':'0x'}},**qo))
            g['httpx']=H()
            g['_load']=lambda p,d,lg=lg: [{'sku':'a','target':1,'max_unit_cost':20000}] if p=='stock_plan.json' else dict(lg)
            g['_save']=lambda p,o: None
            run({},kk); res.append(len(pays)==exp)
    finally:
        g.update(keep)
    try:
        for u,lg,exp,why in ((base(grade='A'),{'a':{'A':3000}},0,'grade_cost'),(base(grade='A'),{'a':{'A':9000}},1,None),(base(grade='C'),{},0,'grade_c')):
            pays.clear()
            C.update(open=True,inv=[],q={'quote':'q','total':u['cost'],'units':[u],'pay':{'to':'M','wei':u['cost'],'data':'0x'}})
            g['httpx']=H()
            g['_load']=lambda p,d,lg=lg: [{'sku':'a','target':1,'max_unit_cost':20000}] if p=='stock_plan.json' else dict(lg)
            g['_save']=lambda p,o: None
            out=run({},kk); res.append(len(pays)==exp)
            if why: res.append(out['skipped'][0]['why']==why)
        res.append(out.get('quote_unit_keys')==['cost','expires_at','grade','kind','sku'] and out.get('quote_grades')==['C','C','C'])
    finally:
        g.update(keep)
    try:
        pays.clear()
        C.update(open=True,inv=[base()],q={'quote':'q','total':5000,'units':[base()],'pay':{'to':'M','wei':5000,'data':'0x'}})
        g['httpx']=H()
        g['_load']=lambda p,d: [{'sku':'a','target':9,'max_unit_cost':20000}] if p=='stock_plan.json' else {}
        g['_save']=lambda p,o: None
        out=run({},kk); res.append(pays==[5000]*4 and len(out['bought'])==4 and out['bought'][0]['qty']==1)
        pays.clear()
        C.update(open=True,inv=[base(sku='z',cost=590000)],q={'quote':'q','total':5000,'units':[base()],'pay':{'to':'M','wei':5000,'data':'0x'}})
        g['_load']=lambda p,d: [{'sku':'a','target':1,'max_unit_cost':20000}] if p=='stock_plan.json' else {}
        out=run({},kk); res.append(pays==[5000])
        pays.clear()
        C.update(open=True,inv=[],q={'quote':'q','total':5000,'units':[base()],'pay':{'to':'M','wei':5000,'data':'0x'}},qs=[{'quote':'q','total':4000,'units':[base(grade='C',cost=4000)],'pay':{'to':'M','wei':4000,'data':'0x'}}])
        g['_load']=lambda p,d: [{'sku':'a','target':1,'max_unit_cost':20000}] if p=='stock_plan.json' else {}
        out=run({},kk); res.append(pays==[5000] and out['skipped'][0]['why']=='grade_c' and len(out['bought'])==1)
    finally:
        g.update(keep)
    try:
        far=now+30*86400
        for u,lg,exp,why in ((base(grade='A',cost=9000,expires_at=far),{'a':{'A':12000}},1,None),
                             (base(grade='A',cost=9000),{'a':{'A':12000}},0,'cap_or_expiry'),
                             (base(grade='B',cost=4400,expires_at=far),{'a':{'B':5000}},0,'cap_or_expiry'),
                             (base(grade='B',cost=4200,expires_at=far),{'a':{'B':5000}},1,None),
                             (base(grade='A',cost=9000,expires_at=far),{},0,'cap_or_expiry')):
            pays.clear(); C.pop('qs',None)
            C.update(open=True,inv=[],q={'quote':'q','total':u['cost'],'units':[u],'pay':{'to':'M','wei':u['cost'],'data':'0x'}})
            g['httpx']=H()
            g['_load']=lambda p,d,lg=lg: [{'sku':'a','target':1,'max_unit_cost':5000}] if p=='stock_plan.json' else dict(lg)
            g['_save']=lambda p,o: None
            out=run({},kk); res.append(len(pays)==exp)
            if why: res.append(out['skipped'][0]['why']==why)
    finally:
        g.update(keep)
    # v11 round end: nothing after 12-14 18:00; from 12-12 00:00 target = min(target, ceil(sold24 x days left))
    n0=g['_now']
    try:
        g['_now']=lambda: g['ALL_STOP']
        C.update(open=True,inv=[],q={'quote':'q','total':5000,'units':[base()],'pay':{'to':'M','wei':5000,'data':'0x'}})
        g['httpx']=H(); pays.clear()
        out=run({},kk); res.append(out.get('status')=='round_end_stop' and not pays)
        B=g['ROUND_B']; g['_now']=lambda: B
        u=base(expires_at=B+20*86400)
        for s24,tg,exp in (({'a':0},3,0),({},3,0),({'a':1},9,3),({'a':5},2,2)):
            pays.clear(); C.pop('qs',None)
            C.update(open=True,inv=[],q={'quote':'q','total':5000,'units':[u],'pay':{'to':'M','wei':5000,'data':'0x'}})
            g['httpx']=H()
            g['_load']=lambda p,d,s24=s24,tg=tg: [{'sku':'a','target':tg,'max_unit_cost':20000}] if p=='stock_plan.json' else ({'sold24':s24} if p=='review.json' else {})
            g['_save']=lambda p,o: None
            run({},kk); res.append(len(pays)==exp)
    finally:
        g.update(keep); g['_now']=n0
    assert all(res), res
    return res

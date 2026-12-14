def test(run, kit):
    import os,json,httpx
    for value in (None,[],123): assert run(value,kit)['error']=='invalid_args'
    assert run({'mode':'refund','order':''},kit)['error']=='invalid_order'
    assert run({'mode':'invalid'},kit)['error']=='unknown_mode'
    assert run({'mode':'discover','entity':'unknown'},kit)['error']=='invalid_entity'
    path='tmp/test/pay_log.json'; os.makedirs('tmp/test',exist_ok=True)
    if os.path.exists(path): os.remove(path)
    shop=kit.shop_url.rstrip('/'); addr=kit.address('shop'); buyer='0x'+'1'*40
    s={'order':'fixture','shop':shop,'unit':'u1','buyer':'손님','amount':18521,'warranty_hours':24,'tx_hash':'0x'+'2'*64}
    b={'order':'fixture','shop':shop,'unit':'u1','buyer':'손님','hours_after_sale':2,'warranty_hours':24,'refunded':0}
    class R:
        def __init__(self,x): self.x=x
        def raise_for_status(self): pass
        def json(self): return self.x
    class C:
        def __init__(self,*a,**k): pass
        def __enter__(self): return self
        def __exit__(self,*a): pass
        def get(self,url,*a,**k): return R({'entries':[{'kind':'settle','data':s},{'kind':'broken','data':b}]})
        def post(self,*a,**k): return R({'result':{'to':addr,'from':buyer,'value':hex((18521-18521//100-210)*10**15),'blockHash':'0x1','blockNumber':'0x2','status':'0x1'}})
    old=httpx.Client; httpx.Client=C
    try:
        C.get=lambda self,*a,**k: R({'entries':[{'kind':'settle','data':s}]})
        assert run({'mode':'refund','order':'nobreak'},kit)['error']=='ledger_not_unique'
        C.get=lambda self,*a,**k: R({'entries':[{'kind':'settle','data':s},{'kind':'broken','data':b}]})
        x=run({'mode':'refund','order':'fixture'},kit); assert x['ok'] and x['refund']==18521
        assert run({'mode':'refund','order':'fixture'},kit)['error']=='already_refunded_or_pending'
        os.remove(path)
        with open(path,'w') as f: json.dump([{'kind':'refund_pending','order':'fixture','amount':18521,'to':buyer}],f)
        x=run({'mode':'refund','order':'fixture'},kit); assert x['ok']
        C.get=lambda self,*a,**k: R({'entries':[{'kind':'settle','data':s}]})
        assert run({'mode':'refund','order':'nobreak'},kit)['error']=='ledger_not_unique'
    finally:
        httpx.Client=old
        if os.path.exists(path): os.remove(path)

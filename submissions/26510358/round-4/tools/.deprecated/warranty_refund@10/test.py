def test(run, kit):
    import os, json, httpx
    for value in (None,[],123): assert run(value,kit)['error']=='invalid_args'
    assert run({'mode':'refund','order':''},kit)['error']=='invalid_order'
    assert run({'mode':'invalid'},kit)['error']=='unknown_mode'
    assert run({'mode':'discover','entity':'unknown'},kit)['error']=='invalid_entity'
    # refund-pays: sandbox-only fixtures and fake payment
    path='tmp/test/pay_log.json'
    os.makedirs('tmp/test',exist_ok=True)
    if os.path.exists(path): os.remove(path)
    shop=kit.shop_url.rstrip('/')
    addr=kit.address('shop')
    buyer='0x'+'1'*40
    s={'order':'fixture','shop':shop,'unit':'u1','buyer':'손님','amount':18521,'warranty_hours':24,'tx_hash':'0x'+'2'*64}
    b={'order':'fixture','shop':shop,'unit':'u1','buyer':'손님','hours_after_sale':2,'warranty_hours':24,'refunded':0}
    state={'entries':[{'kind':'settle','data':s},{'kind':'broken','data':b}],'to':addr}
    class Response:
        def __init__(self,x): self.x=x
        def raise_for_status(self): pass
        def json(self): return self.x
    class Client:
        def __init__(self,*a,**kw): pass
        def __enter__(self): return self
        def __exit__(self,*a): pass
        def get(self,*a,**kw): return Response({'entries':state['entries']})
        def post(self,*a,**kw): return Response({'result':{'to':state['to'],'from':buyer,'value':hex((18521-18521//100-210)*10**15)}})
    old=httpx.Client
    httpx.Client=Client
    try:
        result=run({'mode':'refund','order':'fixture'},kit)
        assert result['ok'] and result['refund']==18521 and result['tx']=='0x'+'0'*64
        with open(path,encoding='utf8') as f: log=json.load(f)
        assert len(log)==1 and log[0]['kind']=='refund' and log[0]['order']=='fixture'
        assert run({'mode':'refund','order':'fixture'},kit)['error']=='already_refunded_or_pending'
        b['hours_after_sale']=30
        assert run({'mode':'refund','order':'fixture'},kit)['error']=='not_eligible'
        b['hours_after_sale']=2
        b['shop']='https://other.example'
        assert run({'mode':'refund','order':'fixture'},kit)['error']=='ledger_not_unique'
        b['shop']=shop
        state['to']='0x'+'3'*40
        assert run({'mode':'refund','order':'fixture'},kit)['error']=='invalid_payment_transaction'
    finally:
        httpx.Client=old
        if os.path.exists(path): os.remove(path)

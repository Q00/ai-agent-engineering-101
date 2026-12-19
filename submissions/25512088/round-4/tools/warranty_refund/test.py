def test(run,kit):
    sale={'order':'o1','buyer':'buyer1','price':649000,'warranty_hours':72,'tx_hash':'0x'+'1'*64}
    broken={'order':'o1','buyer':'buyer1','hours_after_sale':2.5,'refunded':0}
    assert run({'mode':'test_eligible','sale':sale,'broken':broken},kit)=={'eligible':True}
    assert run({'mode':'test_eligible','sale':sale,'broken':dict(broken,hours_after_sale=73)},kit)=={'eligible':False}
    assert run({'mode':'test_eligible','sale':sale,'broken':dict(broken,buyer='impostor')},kit)=={'eligible':False}
    assert run({'mode':'test_eligible','sale':dict(sale,price=650001),'broken':broken},kit)=={'eligible':False}

    import httpx
    old=httpx.Client
    price=649000;credit=10**15;fee=100;network=420
    expected=(price-(price*fee//10000)-network//2)*credit
    class Resp:
        def __init__(self,result):self.result=result
        def raise_for_status(self):pass
        def json(self):return {'result':self.result}
    class Client:
        def __init__(self,**kw):pass
        def __enter__(self):return self
        def __exit__(self,*a):pass
        def post(self,url,json):
            if json['method']=='eth_getTransactionByHash':return Resp({'from':'0x'+'2'*40,'to':'0x'+'3'*40,'value':hex(expected)})
            return Resp({'status':'0x1'})
    try:
        httpx.Client=Client
        payer=run({'mode':'test_payer','rpc':'https://rpc-testnet.maroo.io','sale':sale,'shop':'0x'+'3'*40,'credit':credit,'fee':fee,'network_fee':network},kit)
        assert payer=={'payer':'0x'+'2'*40},payer
    finally:httpx.Client=old

def test(run,kit):
    assert 'cryptographic' in run({},kit)['purpose']
    ctx=run.__globals__
    import hashlib
    d={'shop':'our-shop','order':'fixture-order','sku':'G00000001','buyer':'fixture','amount':1000,'shop_fee':220,'unit':'u-fixture',
       'tx_hash':'0x'+'4'*64,'checkout_hash':'5'*64}
    salt='2'*32
    h=hashlib.sha256(salt.encode()+ctx['canon'](d)).hexdigest()
    blob=[{'seq':22,'kind':'settle','sealed':h,'salt':salt,'data':d}]
    public={'seq':22,'round':4,'kind':'settle','data':{'sealed':h,'order':'fixture-order','shop':'our-shop'}}
    assert ctx['checked'](public,blob)['data']==d
    assert ctx['merge']([public,public],{22:ctx['checked'](public,blob)})[0]['data']==d
    d['amount']=2000
    assert ctx['checked'](public,blob) is None

def test(run,kit):
    from logic import exercise,load
    import sys
    m=load(__file__)
    assert sys.modules[m.__name__] is m
    sku='G02f9f99c'
    def fake(a,k):
        if '구매하겠습니다' not in a['text']:
            return {'reply':f'{sku} | 가격 8,100크레딧 | 등급 B'}
        return {'data':{'checkout_jwt':k.sign_jwt(dict(price=8100,item=sku,claim='B',unit='fixture-kimchi',task=a['task_id']),'shop')}}
    assert exercise(fake,sku,8100)['ok']
    assert not exercise(fake,sku,8200)['ok']

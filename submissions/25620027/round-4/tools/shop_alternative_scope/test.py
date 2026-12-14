from logic import rejected

def test(run,kit):
    choose=lambda *_:(set(),set(),{})
    row={'sku':'G11111111','name':'부추 1봉','category':'부추'}
    history=[{'you':'부추','data':{'sku':row['sku'],'checkout_jwt':'fixture'}},{'other':'그건 안 산다.'}]
    assert rejected('쌈채소?',history,{row['sku']:row},{},choose)=={row['sku']}
    assert not rejected('부추는 비싸면 안 사요.',[],{row['sku']:row},{},choose)
    assert run({},kit)['mode']

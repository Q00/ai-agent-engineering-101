def test(run,kit):
    assert run({},kit)['ok']
    g=run.__globals__; f=g['same_use']
    g['pdict']=lambda:{'skus':{'a':{'name':'두부 300g','category':'두부'},'b':{'name':'다른 두부 300g','category':'두부'},'c':{'name':'계란 300g','category':'계란'}}}
    lines=[{'sku':'c','grade':'A','units':[{}]},{'sku':'b','grade':'A','units':[{}]}]
    assert f({'t':'두부 300g 주세요','lines':lines},['두부'])['sku']=='b'
    assert f({'t':'두부 500g 주세요','lines':lines},['두부']) is None
    assert f({'t':'두부 소포장 주세요','lines':lines},['두부']) is None
    assert f({'t':'두부 대체는 안 돼요','lines':lines},['두부']) is None
    assert f({'t':'두부 주세요','lines':lines},['없는상품']) is None

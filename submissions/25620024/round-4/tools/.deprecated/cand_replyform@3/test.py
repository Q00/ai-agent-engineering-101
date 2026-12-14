def test(run, kit):
    g = run.__globals__; f = g['companion']
    x = {'sku':'e','name':'계란 20구','grade':'A','units':[{'unit':'u','hours':30,'price':100}]}
    c = {'t':'쌀과 계란 20구 함께 요리해요','options':[{'name':'쌀','item':'r'}],'lines':[x]}
    old = g.get('pd_fits'); g['pd_fits'] = lambda t,s: 'yes'
    try:
        assert '100크레딧' in f(c,'쌀 견적')
        assert not f(c,'계란도 안내했습니다')
        assert not f(dict(c,t='쌀과 계란 10구 함께 요리해요'),'쌀')
        assert not f(dict(c,t='쌀과 계란 주세요'),'쌀')
        assert not f(dict(c,hold_checkout=True),'쌀')
        assert not f(dict(c,lines=[dict(x,units=[{'hours':30,'price':100,'reserved':True}])]),'쌀')
        assert not f(dict(c,lines=[dict(x,units=[{'hours':0,'price':100}])]),'쌀')
    finally:
        if old is None: g.pop('pd_fits',None)
        else: g['pd_fits'] = old

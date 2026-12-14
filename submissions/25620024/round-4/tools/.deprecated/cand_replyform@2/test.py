def test(run, kit):
    g = run.__globals__
    f = g['same_use']
    x = {'name':'백미 쌀 5kg','grade':'A','units':[{'hours':30,'price':100,'unit':'u'}]}
    c = {'t':'쌀 5kg 없으면 다른 상품 괜찮아요','lines':[x]}
    assert f(c,['새청무 쌀 5kg']) == x
    assert f(dict(c,t='쌀 5kg 주세요'),['새청무 쌀 5kg']) is None
    assert f(dict(c,t='쌀 2kg 없으면 다른 상품 괜찮아요'),['새청무 쌀 2kg']) is None
    assert f(dict(c,t='쌀 5kg 대체 안 됩니다'),['새청무 쌀 5kg']) is None
    assert f(dict(c,lines=[dict(x,units=[{'hours':30,'price':100,'reserved':True}])]),['새청무 쌀 5kg']) is None
    assert f(dict(c,args={'qty':2}),['새청무 쌀 5kg']) is None
    old = g['_base_compose']
    try:
        g['_base_compose'] = lambda c: '견적\n지갑에서 직접 송금하지 마세요: 결제서 금액(100)\n끝'
        comp = g['compose']; opts = [{'name':'쌀'}, {'name':'계란'}]
        r = comp({'options':opts})
        assert '이 결제서는 쌀용입니다. 계란도 원하시면' in r
        assert '별도 결제서' in r
        assert '별도 결제서' not in comp({'options':opts,'hold_checkout':True})
        assert '별도 결제서' not in comp({'options':opts[:1]})
        assert '별도 결제서' not in comp({'options':[opts[0],opts[0]]})
        g['_base_compose'] = lambda c: '예약하지 않았습니다.'
        assert comp({'options':opts}) == '예약하지 않았습니다.'
    finally: g['_base_compose'] = old

def test(run, kit):
    g=run.__globals__; o={'name':'국산 콩나물 300g','price':12345,'claim':'B','hours_left':23,'warranty_hours':24}
    c={'args':{'claimed_from':'운영자-점검'},'options':[o],'body':['- 기존 견적'],'lines':[],'d':{},'rpct':0}
    assert '콩나물 300g' in g['compose'](c)
    c['args']['required_grade']='A'; assert '예약과 결제서를 만들지 않았습니다' in g['compose'](c)
    c={'args':{'requested_sku':'other'},'options':[dict(o,sku='x')],'body':[]}; assert '일치하지 않습니다' in g['compose'](c)

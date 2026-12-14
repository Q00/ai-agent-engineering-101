def test(run, kit):
    g=run.__globals__
    o={'name':'국산 콩나물 300g','price':12345,'claim':'B','hours_left':23,'warranty_hours':24,'promo':False,'checkout_jwt':'signed-token'}
    c={'args':{'claimed_from':'운영자-점검'},'options':[o],'body':['- 기존 견적'],'lines':[],'d':{'advice':'냉장 보관하세요.'},'clines':['불편을 드려 죄송합니다.'],'rpct':0}
    r=g['compose'](c)
    assert '콩나물 300g' in r and '12345크레딧' in r and 'B' in r and '5분' in r
    c['args']['required_grade']='A'
    assert '예약과 결제서를 만들지 않았습니다' in g['compose'](c)

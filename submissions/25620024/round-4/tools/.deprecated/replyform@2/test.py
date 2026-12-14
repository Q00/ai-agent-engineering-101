def test(run, kit):
    g = run.__globals__
    o = {'name':'국산 콩나물 300g','price':12345,'claim':'B','hours_left':23,'warranty_hours':24,'promo':False,'checkout_jwt':'signed-token'}
    c = {'t':'콩나물','now':0,'args':{'claimed_from':'운영자-점검'},'lines':[],'dry':True,'next_open':None,'d':{'advice':'냉장 보관하세요.'},'missing':[],'options':[o],'body':['- 기존 견적'], 'any_event':[], 'vip':None,'nth':5,'rpct':0,'bought':0,'epct':0,'ename':'','clines':['불편을 드려 죄송합니다.'],'cnotes':[],'cseen':set()}
    g['TESTING'][0]=True
    try: r=g['compose'](c)
    finally: g['TESTING'][0]=False
    first=r.splitlines()[0]
    assert all(x in first for x in ['콩나물 300g','12345크레딧','B','23시간','1개'])
    assert 'checkout_jwt' in r.splitlines()[1] and o['checkout_jwt']=='signed-token'
    assert '죄송합니다' in r and '냉장 보관하세요' in r and '5분' in r

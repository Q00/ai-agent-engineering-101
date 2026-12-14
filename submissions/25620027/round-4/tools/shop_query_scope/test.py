from logic import category_matches, plans
def test(run,kit):
    items={'milk':{'name':'우유 1L','kind':'food','category':'우유'},
           'bread':{'name':'우유 식빵','kind':'food','category':'빵'},
           'case':{'name':'휴대폰 케이스','kind':'goods','category':'잡화'}}
    assert category_matches(items['milk'],'우유')
    assert not category_matches(items['bread'],'우유')
    assert not category_matches(items['case'],'우유')
    row={'item':'우유','category':'우유','sold_category':True,'alternative_categories':['요거트']}
    assert plans([row],'우유만 있어요?',items)[0]['alternative_categories']==[]
    assert plans([row],'우유 없으면 대신 요거트도 괜찮아요.',items)[0]['alternative_categories']==['요거트']
    from logic import category_matches as check_category_matches
    drinks=lambda name,region: {'kind':'food','name':name,'category':region}
    assert not check_category_matches(drinks('유기농 허브차','식품>음료>커피/차'),'커피')
    assert check_category_matches(drinks('코나 커피 337ml 12개입','식품>음료>커피/차'),'커피')
    assert check_category_matches(drinks('콜드브루 원액','식품>음료>커피/차'),'커피')

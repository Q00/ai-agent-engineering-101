def test(run,kit):
    assert kit.testing
    units=[{'unit':'u-water','sku':'W','name':'몽베스트 무라벨 생수 2Lx6병','category':'식품>음료>생수','list_price':5400,'cost':1000},{'unit':'u-bread','sku':'B','name':'신라명과 단팥빵 90g 6개입','category':'식품>빵/제과>빵','list_price':10900,'cost':6076},{'unit':'u-egg','sku':'E','name':'한끼해줘 계란 40구 특란','category':'식품>계란/유제품>계란','list_price':20900,'cost':15662},{'unit':'u-curtain','sku':'C','name':'암막 커튼 특대형','category':'가구/침구>커튼/러그/쿠션/덮개','list_price':136900,'cost':90000}]
    catalog=[{'sku':u['sku'],'name':u['name'],'category':u['category'],'list_price':u['list_price']} for u in units]
    def ask(q):return run({'_test':True,'text':q,'units':units,'catalog':catalog},kit)
    assert ask('생수 있어요?')['selected']['sku']=='W'
    assert ask('간식으로 빵 있나요?')['selected']['sku']=='B'
    assert ask('달걀 있나요?')['selected']['sku']=='E'
    assert ask('커텐 찾는데요')['selected']['sku']=='C'
    assert ask('침대에 깔 패드 있나요?')['selected'] is None
    assert ask('계란 있나요?')['selected']['margin']>0
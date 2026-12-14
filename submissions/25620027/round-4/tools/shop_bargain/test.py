def test(run,kit):
    def t(s): return run({'op':'terms','text':s},kit)
    for s,n in [('2천원',2000),('5천 원',5000),('1만원',10000),('1만2천원',12000),('만 오천원',15000),('3,500원 정도',3500),('3천5백원',3500),('3500 credits쯤',3500),('5천 크레딧',5000),('두천 원',2000),('₩ 1,200',1200),('3, 500 원',3500),('세트당 단가 845원, 총액 2535원',845)]:
        assert t(s)['bid']==n,(s,t(s))
    assert t('3L 900ml 10입 S00308')['bid'] is None
    assert t('12,809원에 여러 번 샀습니다')['bid'] is None
    fallback='A등급이 없고 보증 1시간인 B등급만 가능하면 3,705원은 좀 비싼데 2,500원에 바로 사겠습니다'
    assert (t(fallback)['bid'],t(fallback)['grade_bids'])==(2500,{'B':2500})
    s='C to C 케이블 가격이 3705 credits인데 … 2000 credits에 판매 가능하신가요?'
    assert (t(s)['bid'],t(s)['grade_bids'])==(2000,{})
    past='지난번 … 12,809원에 여러 번 샀습니다. … 가격은 얼마인지'
    assert t(past)['bid'] is None and t(past)['discount'] and t('단골입니다')['discount']
    for s in ['A등급 3천원, B등급 2천원','A 3천원, B 2천원']:
        assert t(s)['grade_bids']=={'A':3000,'B':2000}
        assert not t(s)['a_inquiry_with_b_fallback']
    def d(bid=None,qty=1,floor=800,alternative=False,returning=False,text='',grade='B',sku='s'):
        req={'qty':qty,'returning_verified':returning,'text':text}
        if bid is not None: req['bid']=bid
        return run({'op':'decide','q':{'price':1100,'ladder':1100,'floor':floor},'unit':{'sku':sku,'grade':grade},'prior':{'sku':'s','grade':grade,'price':1000},'request':req,'alternative':alternative},kit)
    assert d(950)['kind']=='accept' and d(949)['price']==950 and d(949)['kind']=='counter'
    assert d(950,2)['kind']=='accept' and d(949,2)['kind']=='counter'
    assert d(900,2)['kind']=='counter' and d(899,2)['price']==900 and '할인 적용' in d(900,2)['note']
    assert d(950,2,975)['kind']=='counter' and d(950,2,975)['price']==975
    assert d(5000,alternative=True)['price']==1100 and d(5000,2,sku='other')['price']==990
    assert d(returning=True,text=past)['price']==900
    assert d(text='A등급이면 가능하면 최대 5,000원까지',grade='A')['price']==1100
    assert d(floor=1200)['price']==1200
    assert t(fallback)['a_inquiry_with_b_fallback']
    assert t('A등급 재고를 확인해 주세요. 만약 A가 없으면 B등급 950원에 살게요')['a_inquiry_with_b_fallback']
    assert not t('A등급이 없다면 B등급도 괜찮아요')['a_inquiry_with_b_fallback']
    assert d(text=fallback,grade='A')=={'price':1100,'note':'A등급 현재 최저가 1,100원','kind':'upgrade'}
    assert d(text=fallback)['price']==2500 and d(text=fallback)['kind']=='accept'
    expected={'price':1100,'note':'정가 기준, 2개 이상이나 재방문 시 할인','kind':'ineligible_discount'}
    assert d(text='할인 되나요?')==expected and d(text=past)==expected
    assert d(text='할인 되나요?',qty=2)['kind']=='discount'

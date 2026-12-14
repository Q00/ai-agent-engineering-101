def test(run,kit):
    g=run.__globals__
    f=g['context_terms']
    empty={'bid':None,'grade_bids':{}}
    examples={'2,500원에 바로 사겠습니다':{'bid':2500},'B등급 2,500원에 구매, A등급이면 최대 5,000원까지 지불':{'bid':None,'grade_bids':{'B':2500,'A':5000}},'같은 바른 볼펜 3세트(세트당 845 credits), 총 2,535 credits':{'bid':845}}
    old=g['load']
    g['load']=lambda name:{'terms_for':lambda text,sku,items,parse: {'bid':1234} if text=='S00001 1,234원에' else parse('')}
    def parse(text): return examples[text] if text else empty
    items=[{'sku':'S00001','name':'바른 볼펜'},{'sku':'S00002','name':'새벽 도시락'}]
    try:
        for text,terms in examples.items():
            assert f(text,'S00001',items,parse,[{'sku':'S00001'}]*2)==terms
        for text in ('S00001 S00002 S00003 합계 12,500원에 구매','S00002 예전에 2,500원에 샀어요','새벽 도시락을 2,500원에 구매','예산 2,500원','판매 가능할까요?'):
            assert f(text,'S00001',items,parse,[{'sku':'S00001'}])==empty
        text=next(iter(examples))
        assert f(text,'S00001',items,parse,['S00001','S00002'])==empty
        assert f(text,'S00001',items,parse,['S00001'],['S00002'])==empty
        assert f('S00001 1,234원에','S00001',items,parse,[])=={'bid':1234}
    finally: g['load']=old

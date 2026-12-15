def test(run,kit):
    g=run.__globals__
    def must_not_load():
        raise AssertionError('delegation should not occur')
    for text in ('담터 둥굴레차 50T C등급 재고가 있나요?', '담터 제품 둥글레차 50T로 결제서 보내 주세요', '둥굴레차 50T는 담터로 구매하겠습니다', '담터 SKU G0746760c C등급 결제서 주세요'):
        out=g['_run']({'text':text,'task_id':'prior-dongseo'},kit,must_not_load)
        assert out['state']=='input_required' and '브랜드가 달라' in out['reply'] and 'data' not in out
    class Candidate:
        def run(self,a,k):
            assert a is args and k is kit
            return {'reply':'ok','state':'input_required'}
    for text in ('한계란 20구 B등급과 C등급의 재고를 알려주세요.', '동서 둥굴레차 50T 재고와 소비기한만 알려주세요.', '둥굴레차 50T C등급 결제서 주세요.', '담터 대추차 50T 재고 있나요?'):
        args={'text':text}
        assert g['_run'](args,kit,Candidate)['reply']=='ok'
    assert g['_run'](args,kit,lambda:None)['state']=='input_required'
    assert run({'_selftest':'multi','phrases':['등급마다','재고 문의']},kit)=={'detected':['등급마다']}
    return {'ok':True}

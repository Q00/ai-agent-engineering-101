def test(run,kit):
    g=run.__globals__
    class Candidate:
        def run(self,a,k):
            assert a is args and k is kit
            return {'reply':'ok','state':'input_required'}
    args={'text':'한계란 20구 B등급과 C등급의 현재 재고 수량, 가격과 소비기한을 각각 알려주세요.'}
    assert g['_run'](args,kit,Candidate)['reply']=='ok'
    assert g['_run'](args,kit,lambda:None)['state']=='input_required'
    assert run({'_selftest':'multi','phrases':['등급마다','재고 문의']},kit)=={'detected':['등급마다']}
    return {'ok':True}
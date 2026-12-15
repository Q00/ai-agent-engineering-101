def test(run,kit):
    assert kit.testing
    import httpx, time as _t
    def no(*a,**k): raise AssertionError('network in test')
    og,op=httpx.get,httpx.post
    httpx.get=no; httpx.post=no
    try:
        ps=[{'id':2904,'author':'c','text':'kcwarni-mart 안내가 찜찜해요','time':1795616083},{'id':2903,'author':'b','text':'kcwarni-mart 잘 샀어요'}]
        r=run({'op':'check','test_pages':[ps]},kit)
        assert [x['id'] for x in r['posts']]==[2904,2903] and r['posts'][0]['negative'] and r['complete'],r
        r=run({'op':'look','ids':[2904],'test_pages':{'2904':[ps[0]]}},kit)
        assert r['posts'][0]['id']==2904,r
        st={'seen':[2904],'replied':{}}
        ok='안내 문구를 고쳤습니다. 알려 주셔서 고맙습니다.'
        assert run({'op':'reply','post':2904,'text':ok,'test_state':st,'test_last':{}},kit)['ok']
        assert run({'op':'reply','post':2904,'text':'짧다','test_state':st,'test_last':{}},kit)['reason']=='length'
        assert run({'op':'reply','post':2904,'text':'바로 돌려드립니다 죄송합니다','test_state':st,'test_last':{}},kit)['reason']=='banned'
        assert run({'op':'reply','post':9999,'text':ok,'test_state':st,'test_last':{}},kit)['reason']=='not_seen'
        assert run({'op':'reply','post':2904,'text':ok,'test_state':{'seen':[2904],'replied':{'2904':{}}},'test_last':{}},kit)['reason']=='already_replied'
        w=run({'op':'reply','post':2904,'text':ok,'test_state':st,'test_last':{'last_time':_t.time()-100}},kit)
        assert (not w['ok']) and 0<w['wait']<=201,w
        return True
    finally:
        httpx.get,httpx.post=og,op

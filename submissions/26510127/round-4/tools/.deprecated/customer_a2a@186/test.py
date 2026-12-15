import json

def test(run, kit):
    out=run({'text':'소파 구매할게요','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert 'reply' in out
    if 'checkout_jwt' in out.get('data',{}):
        assert out['data']['checkout_jwt']
    out2=run({'text':'없는상품','data':{},'claimed_from':'x','task_id':'t2','context_id':'c','history':[]},kit)
    assert '카테고리' in out2['reply']
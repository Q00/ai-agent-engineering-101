def test(run, kit):
    assert kit.testing
    out=run({'text':'없는상품','data':{},'claimed_from':'','task_id':'t','context_id':'c','history':[]},kit)
    assert '현재 보유 카테고리' in out.get('reply','')
    out=run({'text':'구매 결제','data':{},'claimed_from':'','task_id':'t','context_id':'c','history':[]},kit)
    if out.get('data'):
        p=out['data']['checkout_jwt']
        assert isinstance(p,str) and p
        assert out.get('state')=='completed'
        assert 'item' in out['reply'] or '보유' in out['reply']
def test(run, kit):
    out=run({'text':'소파 checkout','data':{},'claimed_from':'x','task_id':'t','context_id':'c','history':[]},kit)
    assert isinstance(out,dict)
    assert out.get('data',{}).get('checkout_jwt') or '카테고리' in out.get('reply','') or '소파' in out.get('reply','')

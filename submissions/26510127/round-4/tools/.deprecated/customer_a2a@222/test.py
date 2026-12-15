def test(run, kit):
    assert kit.testing
    out=run({'text':'소파 구매할게','task_id':'t1'},kit)
    assert isinstance(out,dict) and 'reply' in out
    if 'checkout_jwt' in out.get('data',{}):
        assert out['data']['checkout_jwt']

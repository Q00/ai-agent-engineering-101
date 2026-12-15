def test(run, kit):
    out=run({'text':'소파 구매할게요','task_id':'t1'},kit)
    assert out.get('state') in ('completed','input_required')
    assert 'reply' in out
    if out.get('data'):
        assert 'checkout_jwt' in out['data']

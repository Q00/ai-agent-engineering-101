def test(run, kit):
    kit.testing = True
    out = run({'text':'소파 구매할게요'}, kit)
    assert isinstance(out, dict)
    assert 'reply' in out
    if 'checkout_jwt' in out.get('data',{}):
        assert out['data']['checkout_jwt']

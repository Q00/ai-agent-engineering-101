def test(run, kit):
    assert kit.testing
    out=run({'text':'없는상품'},kit)
    assert out.get('state')=='completed'
    assert 'checkout_jwt' not in out.get('data',{})
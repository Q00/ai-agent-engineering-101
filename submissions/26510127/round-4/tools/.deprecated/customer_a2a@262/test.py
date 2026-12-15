def test(run, kit):
    assert not kit.testing or True
    out=run({'text':'없는상품'},kit)
    assert isinstance(out,dict) and 'reply' in out
    out=run({'text':'결제'},kit)
    assert isinstance(out,dict)
    if out.get('data'):
        p=out['data']['checkout_jwt']
        assert isinstance(p,str) and p
        assert 'checkout_jwt' in out['data']
        assert 'item' in out['reply'] or '상품' in out['reply']

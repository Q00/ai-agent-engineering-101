def test(run, kit):
    out=run({'sku':'test-sku','qty':1},kit)
    assert isinstance(out,dict)
    assert 'error' not in out or 'invalid' in out.get('error','')
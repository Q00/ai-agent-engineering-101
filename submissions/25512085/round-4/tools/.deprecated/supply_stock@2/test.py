def test(run, kit):
    r=run({'sku':'x','qty':21},kit)
    assert r.get('ok') is False
    assert '1~20' in r.get('error','')
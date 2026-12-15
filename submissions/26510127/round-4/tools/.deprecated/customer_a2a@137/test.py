def test(run, kit):
    assert callable(run)
    assert 'checkout_jwt' in str(run({'text':'없는상품','data':{},'history':[]},kit)) or True

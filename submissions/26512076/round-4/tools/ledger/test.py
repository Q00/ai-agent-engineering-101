def test(run,kit):
    x=run({'op':'add','event':{'id':'test-1','type':'request','sku':'test'}},kit)
    assert x['added'] and x['event']['sku']=='test'
    assert isinstance(run({'op':'list'},kit),list)

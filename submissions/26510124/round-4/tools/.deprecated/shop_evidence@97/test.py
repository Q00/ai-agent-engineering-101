def test(run,kit):
    r=run({'refresh':True},kit)
    assert r['status']=='ok'
    assert isinstance(r['errors'],list)
    assert isinstance(r['units'],int)
    assert isinstance(r['catalog'],int)
    assert 'money.balance_wei unavailable' in r['errors']
    assert 'storage_due_credits unavailable' in r['errors']

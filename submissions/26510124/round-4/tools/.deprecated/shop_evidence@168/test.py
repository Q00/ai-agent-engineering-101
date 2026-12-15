def test(run,kit):
    r=run({'refresh':True},kit)
    assert r['status']=='ok'
    assert 'errors' in r
    import json
    e=json.load(open('state/shop/evidence.json'))
    assert e['round']==4
    assert 'money' in e and 'fees' in e and 'units' in e
    assert isinstance(e['units'],list)
    assert json.load(open('state/shop/evidence_raw.json'))['raw']

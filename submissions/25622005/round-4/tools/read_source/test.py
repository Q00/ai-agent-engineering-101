def test(run, kit):
    r=run({'path':'tools/customer_handler/logic.py','offset':0,'length':4000},kit)
    assert isinstance(r,dict) and 'total_length' in r and 'content' in r
    assert len(r['content'])<=4000
    assert r['ok']
    assert not run({'path':'../owner_policy.json','offset':0,'length':1},kit)['ok']

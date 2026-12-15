def test(run, kit):
    assert run({'file':'../secrets','offset':0,'length':10},kit).get('error')
    assert run({'file':'logic.py','offset':-1},kit).get('error')
    assert run({'file':'test.py','length':7001},kit).get('error')
    return True
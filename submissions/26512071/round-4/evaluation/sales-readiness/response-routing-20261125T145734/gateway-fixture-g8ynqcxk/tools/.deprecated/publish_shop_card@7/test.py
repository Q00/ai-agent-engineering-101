def test(run,kit):
    r=run({},type('K',(),{'testing':True})())
    assert r.get('error')=='fixture_only_no_live_io'
    assert run({'x':1},type('K',(),{'testing':True})())['error']=='unexpected_arguments'

def test(run,kit):
    r=run({'quote':'q-test','total':1,'pay':{'to':'0x0','wei':'1','data':'0x'}} ,kit)
    assert 'ok' in r or 'status' in r
    return 'ok'

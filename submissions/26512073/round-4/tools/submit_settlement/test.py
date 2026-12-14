def test(run,kit):
    assert 'error' in run({},kit)
    p={'mandate':{},'sig':'fixture'}
    b={'order':{},'checkout_jwt':'fixture','checkout_mandate':p,'payment_mandate':p}
    assert run({'body':b},kit)=={'validated':True}
    b['payment_mandate']={}
    assert 'error' in run({'body':b},kit)

def test(run,kit):
    r=run({'save_candidate':True,'live_check':True},kit)
    assert r=={'ok':True,'cases':12,'live':None,'saved_candidate':False,'deployed':False}
    return True
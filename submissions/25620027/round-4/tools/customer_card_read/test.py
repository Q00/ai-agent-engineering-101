from logic import profile_policy
def test(run,kit):
    assert run({'customer':'../notes'},kit)=={}
    policy={'allowed':lambda *a:True,'choice_rank':lambda *a:('original',),'describe':lambda u,*_:u}
    data={'variant':'V1','arm':'B','hide_c':True,'earliest_expiry':100,'prefer_long_life':True}
    rule=profile_policy(policy,data,10)
    assert not rule['allowed']({'grade':'C','expires_at':150},{},10)
    assert not rule['allowed']({'grade':'A','expires_at':99},{},10)
    assert rule['allowed']({'grade':'B','expires_at':100},{},10)
    assert rule['next_window'](None,10)==''
    assert rule['choice_rank']({'grade':'B','expires_at':400},{},{},'',{}) < rule['choice_rank']({'grade':'A','expires_at':110},{},{},'',{})

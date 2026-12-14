from logic import fish_expectation, fish_gate
def test(run,kit):
    t=36000
    ab={'grade':'B','cost':5000,'expires_at':t+30000}
    c={'grade':'C','cost':5334,'expires_at':t+30000}
    refs={'at':t,'ab_net':1900,'c_net':-1400,'c_sold':1,'c_expired':0}
    assert fish_expectation([ab,ab,c],refs,t)<=0
    assert fish_gate([ab,ab,c],refs,t,True)[0] is False
    assert fish_gate([ab,ab,ab,c],refs,t,True)==(True,None)
    assert not fish_gate([ab,ab,ab,c],refs,t,False)[0]

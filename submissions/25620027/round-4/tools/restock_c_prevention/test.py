from logic import egg_value,night_quote_gate,run as logic_run
def test(run,kit):
    units=[{'grade':'A','cost':5000,'expires_at':10000},{'grade':'C','cost':4000,'expires_at':10000}]
    egg='Gab7c8b3d'; kim='G02f9f99c'; now=100
    assert night_quote_gate(egg,units,None,now,2,0)==(False,'strict_c_rejected')
    for ev,allowed,reason in ((0,False,'egg_mixed_profit_not_positive'),(1,True,None),
                              (None,False,'egg_mixed_profit_unproven')):
        helper={'egg_expectation':lambda *_:ev}
        assert night_quote_gate(egg,units,None,now,2,0,egg_module=helper)==(allowed,reason)
    assert night_quote_gate(egg,[units[1]],None,now,1,0,egg_module=helper)==(False,'c_exception_requires_exactly_one_mixed')
    assert night_quote_gate(kim,units,None,now,2,0,egg_module=helper)==(False,'c_reference_missing')
    life=now+72*3600
    lot=[{'grade':'B','cost':5000,'expires_at':life},{'grade':'C','cost':3500,'expires_at':life}]
    assert night_quote_gate(kim,lot,5000,now,2,0)==(True,None)
    assert night_quote_gate(kim,[lot[0],{**lot[1],'cost':3600}],5000,now,2,0)==(False,'c_cost_over_70_pct')
    assert night_quote_gate(kim,[lot[0],{**lot[1],'expires_at':life-1}],5000,now,2,0)==(False,'c_life_below_72h')
    assert night_quote_gate(kim,[lot[0],lot[1],lot[1]],5000,now,3,9)==(False,'c_exception_requires_exactly_one_mixed')
    assert night_quote_gate(kim,[lot[1]],5000,now,1,9)==(False,'c_exception_requires_exactly_one_mixed')
    fetch={'egg_expectation':lambda _,stats,__:stats['grade_net'].get('C')}
    assert egg_value(units,{'c_sold':0,'c_expired':4,'grade_net':{}},now,fetch)==0
    assert egg_value(units,{'c_sold':0,'c_expired':3,'grade_net':{}},now,fetch) is None
    assert logic_run({},None)['supported']

def test(run,kit):
    sku='G02f9f99c'
    brake={'primary_ab':[{'sku':sku,'stock_ab':0,'qty':4}]}
    def budget(cap,wallet):
        return run({'op':'attack_budget','case':[brake,sku,4,cap,120000,wallet,0,0,205,8000]},kit)['result']
    assert budget(38000,4000000)==[4,38000,False,True]
    assert budget(7000,4000000)==[1,120000,True,True]
    assert budget(38000,3800000)==[0,0,False,True]
    assert run({'op':'attack_grade','qty':4,'grades':['A','B','B','A']},kit)['status']==402
    assert run({'op':'attack_grade','qty':4,'grades':['A','B','C','C']},kit)['status']==422
    assert run({'op':'attack_grade','qty':4,'grades':['A','B','B']},kit)['status']==422
    def retry(pending,end,attempt,reason='strict_c_rejected'):
        return run({'op':'attack_retry','reason':reason,'case':[pending,end,100,attempt,4]},kit)['next']
    assert list(retry(False,280,0))==['strict_c_rejected',3]
    assert retry(False,280,5) is None
    assert retry(True,280,0) is None
    assert retry(False,129,0) is None
    assert retry(False,280,0,'quote_exceeds_budget') is None

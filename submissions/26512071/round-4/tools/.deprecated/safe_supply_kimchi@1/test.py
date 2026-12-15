def test(run, kit):
    assert run({'execute':True,'go':True,'mandate_id':'kimchi-one-unit-20251125-v1','max_tokrw':20},kit)['ok'] is False
    assert run({'execute':False,'go':False,'mandate_id':'wrong','max_tokrw':20},kit)['ok'] is False

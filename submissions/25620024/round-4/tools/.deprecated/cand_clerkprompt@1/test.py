def test(run, kit):
    r=run({},kit)
    assert r['candidate']=='cand_clerkprompt'
    assert r['base']=='clerkprompt'
    assert '미예약' in r['instruction']
    assert '최대 한 개' in r['instruction']
    assert r['evaluation']['metric']=='f_missing_rate'

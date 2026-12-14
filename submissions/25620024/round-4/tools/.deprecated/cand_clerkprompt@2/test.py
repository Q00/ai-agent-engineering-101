def test(run, kit):
    r=run({},kit)
    assert r['candidate']=='cand_clerkprompt'
    assert r['base']=='clerkprompt'
    assert '입고 공지' in r['instruction']
    assert '미예약' in r['instruction']
    assert '최대 한 개' in r['instruction']
    assert r['evaluation']['metric']=='f_missing_rate'

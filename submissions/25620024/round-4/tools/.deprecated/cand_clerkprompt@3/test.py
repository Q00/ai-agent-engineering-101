def test(run, kit):
    r=run({}, kit)
    assert r['candidate']=='cand_clerkprompt'
    assert r['base']=='clerkprompt'
    assert '더 작은 포장' in r['instruction']
    assert '더 긴 기한' in r['instruction']
    assert '판매 가능 재고' in r['instruction']
    assert r['evaluation']['metric']=='f_quote_drop'
    assert r['evaluation']['baseline']=='최근 6시간'
    assert r['evaluation']['success']=='10% 이하'
    assert '3시간' in r['evaluation']['stop']
    assert '3시간' in r['evaluation']['verdict_at']

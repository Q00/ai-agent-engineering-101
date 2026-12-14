def test(run, kit):
    r=run({'text':'G1234abcd 취나물과 계란 20구 안팎 B등급 이상을 찾습니다','lines':[{'sku':'G1234abcd','name':'취나물'},{'sku':'G9999eeee','name':'계란'}]},kit)
    assert 'G1234abcd' in r['skus']
    assert any(x.get('name')=='취나물' for x in r['requested'])
    egg=next(x for x in r['requested'] if x.get('name')=='계란')
    assert egg['qty_spec']=='20구' and egg['grade_min']=='B'

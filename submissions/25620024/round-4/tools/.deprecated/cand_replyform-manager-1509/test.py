def test(run, kit):
    r=run({'requested_sku':'G1234abcd','options':[{'sku':'G1234abcd','name':'취나물','unit_weight':'200g','pack_qty':'1봉'}],'quantity':2},kit)
    assert r['eligible'] and '취나물 (200g·입수 1봉)' in r['reply']
    assert '예약 수량: 2개' in r['reply']
    r2=run({'requested_sku':'Gnope999','options':[{'sku':'G1234abcd','name':'취나물'}]},kit)
    assert not r2['eligible']

def test(run, kit):
    assert run({'buyer':'a','purchases':2},kit)['discount_percent']==5
    assert run({'buyer':'a','purchases':[1,2,3]},kit)['purchase_number']==4
    assert run({'buyer':'a','purchases':1},kit)['discount_percent']==0

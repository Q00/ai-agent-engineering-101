def test(run, kit):
    assert run({'target_price':1000,'hours_left':80},kit)['price']==1000
    assert run({'target_price':1000,'hours_left':60},kit)['price']==950
    assert run({'target_price':1000,'hours_left':36},kit)['price']==850
    assert run({'target_price':1000,'hours_left':10,'clearance_price':500},kit)['price']==200

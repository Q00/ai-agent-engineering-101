def test(run,kit):
 u={'sku':'x','cost':1000,'perishable':True,'expiry':2000000000,'now':1999990000}
 assert run({'unit':u,'price':1500,'min_hours':1},kit)['status']=='issued'
 assert run({'unit':dict(u,expiry=1999990000),'price':1500,'min_hours':1},kit)['error']=='expired_or_missing_expiry'
 assert run({'unit':u,'price':823,'min_hours':1,'near_expiry_verified':True},kit)['status']=='issued'
 assert run({'unit':u,'price':822,'min_hours':1,'near_expiry_verified':True},kit)['error']=='loss_exceeds_50_percent'
 assert run({'unit':u,'price':1000,'min_hours':1},kit)['error']=='not_profitable_after_costs'
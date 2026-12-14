from logic import rates,rows_for

def test(run,kit):
    assert rates(10000,9400,12000)=={'regular':10000,'reserved':9500}
    assert rates(10000,9501,12000)==None
    assert rates(10000,9000,12000,True)=={'regular':10500,'reserved':10000}
    assert rates(10000,9000,10499,True)==None
    fish='G0d8316fb'; egg='Gab7c8b3d'
    goods={s:{'kind':'food','list_price':12000,'name':n} for s,n in ((fish,'가자미'),(egg,'계란 20구'))}
    lines=[{'sku':sku,'net':15,'rev':100} for sku in goods]
    assert list(rows_for(goods,lines))==[fish]
    assert run({},kit)['hold_seconds']==1500

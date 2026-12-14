from logic import ordinary_price, floor_gap
def test(run,kit):
    assert callable(ordinary_price)
    fees={'now':1_800_000_000,'market_fee_bps':100,'network_fee_credits':210}
    cost=lambda row,q,f:row['floor']
    def price(floor,cap):
        row={'sku':'G1','grade':'B','kind':'food','cost':1000,'list_price':20000,'floor':floor}
        quote=lambda *a:{'price':10**15,'floor':floor,'grade_floor':floor,'grade_ceiling':cap,'grade_eligible':False,
                         'reference':'owner_cap_below_floor','owner_requested':cap,'owner_ceiling':cap}
        return ordinary_price(row,{'text':''},{},fees,quote,lambda q,*a:{'price':q['price']},None,set(),
                              lambda r,q,f:q,cost,lambda *a:None)
    assert price(11000,10000)['price']==11000
    assert price(11000,10000)['reference']=='floor_price_below_cap_gap'
    assert price(11001,10000) is None

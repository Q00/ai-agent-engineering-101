from logic import price

def test(run, kit):
    row={'unit':'x','sku':'G02f9f99c','grade':'C','kind':'food','cost':100,'list_price':200,'expires_at':10000}
    offer={**row,'offer_until':200,'price':50,'action':'stepped_discount'}
    ordinary={'price':150}
    book={'approval':'owner_45_auto','at':100,'offers':{'x':offer}}
    assert price(row,ordinary,100,book)['note']=='임박 할인'
    assert price(row,ordinary,100,{**book,'offers':{'x':{**offer,'price':49}}})==ordinary

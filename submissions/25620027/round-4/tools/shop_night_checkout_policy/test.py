from logic import current_request, recovery_price, clean_customer_lines
def test(run,kit):
    match={'parse': lambda *args:{'need_hours':24,'deadline':None}}
    assert current_request(match,'오늘 먹을 고등어',100)['need_hours'] is None
    assert current_request(match,'오늘 먹을 고등어, 기한 24시간 이상',100)['need_hours']==24
    first={'sku':'fish','grade':'B','kind':'food','cost':5003,'list_price':9000}
    price={'cost_with_supply_gas':5208}
    fees={'market_fee_bps':100,'network_fee_credits':210}
    ledger={'ts':100,'pairs':{'fish:B':[[5,5370],[8,6106],[9,5643]]}}
    assert recovery_price(first,price,fees,ledger,100,{'budget':5473})['price']==5473
    assert recovery_price(first,price,fees,ledger,100,{'budget':5472}) is None
    assert recovery_price({**first,'grade':'C'},price,fees,ledger,100,{}) is None
    assert clean_customer_lines(['생선 · 현재 판매가 조건 미충족 · 10시간'])==['생선 · 10시간']

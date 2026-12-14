from logic import market_trial_price
def test(run,kit):
    assert market_trial_price({'unit':'fixture'},{'reference':'owner_price','owner_requested':13000},{})[
        'owner_requested']==13000
    assert market_trial_price({'unit':'fixture'},{'reference':'food_clearance','price':10000},{})['price']==10000

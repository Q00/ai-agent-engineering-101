def test(run,kit):
    assert run({},kit)['mode']=='stock-checked refrigerator offer and visit reminder'

    assert callable(__import__('logic').delivered_recent)
    from logic import fridge_checkout_copy
    assert fridge_checkout_copy({'reply':'기존 답','data':{}},'task')['reply']=='기존 답'

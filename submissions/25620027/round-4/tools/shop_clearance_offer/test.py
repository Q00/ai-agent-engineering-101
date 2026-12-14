def test(run,kit):
    assert run({},kit)['mode']=='one current discount unit, existing checkout control'

previous_test=test
def test(run,kit):
    previous_test(run,kit)

    import logic
    assert logic.without_discount({'reply':'재고 확인\n임박 할인\n임박 할인: 저가'})['reply']=='재고 확인'

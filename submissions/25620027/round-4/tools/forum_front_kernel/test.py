def test(run,kit):
    assert run({},kit)['mode'].startswith('five-minute')

    assert callable(__import__('logic').fridge_footer)

    assert callable(__import__('logic').latest_clearance)

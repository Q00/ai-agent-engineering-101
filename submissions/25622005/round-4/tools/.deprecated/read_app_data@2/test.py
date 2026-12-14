def test(run, kit):
    result = run({'file': ['price_plan.json', 'promo_plan.json']}, kit)
    assert set(result) == {'price_plan.json', 'promo_plan.json'}
    assert all(isinstance(value, dict) for value in result.values())
    assert 'not allowed' in run({'file': '../secret'}, kit)['../secret']['error']

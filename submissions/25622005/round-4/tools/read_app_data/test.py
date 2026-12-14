def test(run,kit):
    x=run({'file':['finance_plan.json','../secret']},kit)
    assert 'finance_plan.json' in x and 'not allowed' in x['../secret']['error']

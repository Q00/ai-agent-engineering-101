def test(run, kit):
    apply_rows = run.__globals__['apply_rows']
    current = [{'unit':'c1','등급':'C','가격':10},{'unit':'b1','등급':'B','가격':20}]
    plan = [{'unit':'c1','등급':'C','가격':5},{'unit':'b1','등급':'B','가격':15}]
    updated, changed, planned = apply_rows(current, plan)
    assert changed == 1 and planned == 1
    assert updated[0]['가격'] == 5 and updated[1]['가격'] == 20

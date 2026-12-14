def test(run, kit):
    apply_rows = run.__globals__['apply_rows']
    current = [{'unit':'a1','등급':'A','가격':10},{'unit':'b1','등급':'B','가격':20},{'unit':'c1','등급':'C','가격':30},{'unit':'x','등급':'B','가격':40}]
    plan = [{'unit':'a1','등급':'A','가격':9},{'unit':'b1','등급':'B','가격':18},{'unit':'c1','등급':'C','가격':25},{'unit':'missing','등급':'A','가격':1}]
    updated, changed, planned = apply_rows(current, plan)
    assert changed == 3 and planned == 4
    assert [r['가격'] for r in updated] == [9,18,25,40]

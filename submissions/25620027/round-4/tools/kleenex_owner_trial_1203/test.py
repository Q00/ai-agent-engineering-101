import httpx
from logic import quote_grade, SKU, run as unit_run


def test(run, kit):
    econ={'pricing':lambda unit,*args:{'floor':18000,'market_cap':21900,'decision':'eligible'}}
    nonfood={'kind':'goods'}
    def evaluate(grade='A', cost=17100, total=17300, count=1, now=100):
        q={'quote':'q-fixture','units':[{'sku':SKU,'grade':grade,'cost':cost} for _ in range(count)],
           'goods':cost,'total':total}
        reply=httpx.Response(402,json=q)
        return quote_grade(reply,21900,nonfood,{}, {}, {},econ,now,180)
    assert evaluate()[0] is None and evaluate('B')[0] is None
    assert evaluate('C')[0]=='not_ab_one_unit'
    assert evaluate(count=2)[0]=='unknown_quote_units'
    assert evaluate(total=21901)[0]=='quote_above_existing_cap'
    assert evaluate(now=155)[0]=='not_enough_time'
    assert evaluate(cost=0)[0]=='unproved_unit_cost'
    assert unit_run({'op':'buy','qty':2},kit)=={'state':'invalid_operation'}

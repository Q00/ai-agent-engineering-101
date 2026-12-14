import httpx
from logic import VEGETABLES,cohort_failure,quote

def test(run,kit):
    sku=VEGETABLES[0]
    assert len(VEGETABLES)==4 and run({},kit)['skus']==list(VEGETABLES)
    now=25000
    c={'signal':'approved_veg_ab','bought_at':10,'qty':2,'sold':1,'expired':0}
    assert cohort_failure(c,now)
    assert not cohort_failure({**c,'sold':2},now)
    assert cohort_failure({**c,'sold':2,'expired':1},now)
    for grades,status in (('AB',402),('AC',422),('CC',422),('A',422)):
        fake=lambda body:httpx.Response(402,json={'units':[{'grade':g} for g in grades]})
        guarded=quote(fake,{sku})
        assert guarded({'sku':sku,'qty':2}).status_code==status
        assert guarded({'sku':'outside','qty':2}).status_code==402
    return True

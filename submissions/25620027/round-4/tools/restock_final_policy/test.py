from collections import Counter
from logic import PAYDAY,TEA,EGG,TV,rank,register_payday,payday_room

def test(run,kit):
    k='G02f9f99c';f='G045659e8';t='G3c4127d8';x='other'
    catalog={t:{'kind':'food','shelf_hours':720},TEA:{'kind':'food','shelf_hours':720}}
    ordered=rank([(s,1) for s in (TV,x,t,TEA,k,f)],catalog,Counter({k:2,TEA:8}),
                 {f:{'net':14},k:{'net':35}}, {TEA:(2,4)})
    assert [s for s,_ in ordered]==[f,k,TEA,t,x]
    state={}
    assert not register_payday(state,PAYDAY-5)
    a=PAYDAY+90;b=a+1200
    assert register_payday(state,a)==[a]
    assert register_payday(state,b)==[a,b]
    assert not register_payday(state,b+1200)
    sale={'kind':'supply','round':4,'ts':a+60,'seq':5,'data':{'shop':'ours','sku':EGG,'qty':6,'total':149600,'tx_hash':'mock'}}
    proof=payday_room([a,b],[sale,sale],'ours',205)
    assert proof['remaining']==195 and proof['egg_remaining']==2
    assert run({},kit)['payday_eggs']==8

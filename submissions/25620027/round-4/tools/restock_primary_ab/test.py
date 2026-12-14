from logic import EGG, PRIMARY_EGG_WINDOW_CAP, peak_trial_wanted, priority
def test(run,kit):
    now=1795850400
    tofu='G5c96ee78'
    sales=[{'kind':'settle','ts':now-10,'data':{'sku':s,'shop':'fixture','grade':'B'}}
           for s in (EGG,tofu) for _ in range(7)]
    ctx={'catalog':[{'sku':s,'list_price':10000} for s in (EGG,tofu)], 'slot':now,
         'confirmed':[],'regular':[],'trial':[],'floor':[],'public':sales,'brake':{'remaining_credits':90000}}
    ref={'sold_cost_24h':{'at':now,'ab_sales':{EGG:48,tofu:48}}}
    out=priority(ctx,[],{EGG:10,tofu:10},{'fixture'},set(),now,{'enabled':True},reference=ref)
    assert PRIMARY_EGG_WINDOW_CAP==4
    assert {r['sku']:r['wanted'] for r in out}=={EGG:6,tofu:3}  # C-013 3h cover
    assert peak_trial_wanted(now,EGG,4,10)==4

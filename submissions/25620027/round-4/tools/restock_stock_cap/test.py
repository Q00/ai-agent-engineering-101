from logic import limit_plan
from collections import Counter
def test(run,kit):
    egg,kimchi,green='Gab7c8b3d','G02f9f99c','G35745411'
    now=10000
    menu=[{'sku':s,'kind':'food','shelf_hours':120} for s in (egg,kimchi,green)]
    stock=[{'sku':s,'grade':'C','expires_at':now+86404} for s,n in [(egg,47),(kimchi,20),(green,3)] for _ in range(n)]
    targets={egg:6,kimchi:4,green:6}
    base=[(s,n) for s,n in targets.items()]
    left,block=limit_plan(base,menu,stock,targets,Counter(),Counter(),[],now,{egg,kimchi})
    assert left==[(egg,3),(kimchi,3)] and block[green]['reason']=='c_stock_cap'
    assert not limit_plan([(egg,6)],menu,stock,targets,Counter(),Counter(),[],now)[0]
    seven_day_kimchi={**menu[1],'shelf_hours':168}
    assert not limit_plan([(kimchi,4)],[seven_day_kimchi],stock,targets,Counter(),Counter(),[],now)[0]
    tea='G0746760c'
    day7={'sku':tea,'kind':'food','shelf_hours':168}
    stale=[{'sku':tea,'grade':'C','expires_at':now+86405} for _ in range(20)]
    assert limit_plan([(tea,2)],[day7],stale,{tea:4},Counter(),Counter(),[],now)[0]==[(tea,2)]
    assert not limit_plan([(tea,2)],[{**day7,'shelf_hours':167}],stale,{tea:4},Counter(),Counter(),[],now)[0]
    sku='Gab7c8b3d'; now=1000
    c=lambda expiry:{'sku':sku,'grade':'C','status':'stock','expires_at':expiry}
    catalog=[{'sku':sku,'kind':'food','shelf_hours':96}]
    items=[c(now+86399)]*23+[c(now+86400)]
    assert limit_plan([(sku,3)],catalog,items,{sku:6},{sku:0},{sku:10},[],now)[0]==[(sku,3)]

from logic import history,purchases

def test(run,kit):
    def row(n,t,kind='supply',shop='SUNGJINHO'):
        return dict(seq=n,ts=t,kind=kind,data=dict(shop=shop,sku='Gab7c8b3d',qty=2,total=500,storage=14,fees=80))
    log=[row(1,90),row(2,100),row(3,101,shop='Other'),row(4,102,'settle')]
    rows=[r for chunk,_,_ in history(lambda p:log,100) for r in chunk]
    own=purchases(rows,'SUNGJINHO',100,120)
    assert len(own)==1 and own[0]['total']==594 and own[0]['qty']==2

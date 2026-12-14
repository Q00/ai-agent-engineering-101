from logic import profitable_ab
def test(run,kit):
    egg='Gab7c8b3d';green='G35745411';now=100000
    rows=[]
    for sku,quality,count in [(egg,'A',4),(green,'B',2),(green,'C',2)]:
        prefix=sku+quality
        rows.append({'round':4,'ts':now-30,'kind':'supply','seq':len(rows),
                     'data':{'shop':'ours','sku':sku,'qty':5 if sku==egg else 3,'units':[prefix+str(i) for i in range(count)]}})
        rows.extend({'round':4,'ts':now-20,'kind':'settle','seq':100+i,
                     'data':{'shop':'ours','sku':sku,'unit':prefix+str(i),'grade':quality,'amount':8500,'cost':5000}}
                    for i in range(count))
    ok,active=profitable_ab(rows,{'aliases':['ours']},now)
    assert ok=={egg,'G02f9f99c'} and active[egg]['ab_sold']==4 and active[egg]['bought']==5 and active[egg]['net']>0

    assert active['G02f9f99c']['decision']=='missing_profit_data_owner_fallback'
    from logic import live_plan
    assert live_plan([(egg,3),(green,1)],[('G0746760c',1)],{egg:(9,10)})==[
        (egg,3),('G0746760c',1),(green,1)]

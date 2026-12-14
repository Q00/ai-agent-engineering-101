from logic import offers

def test(run,kit):
    now=24000
    rec=[('G11111111','코나 커피',1),('G22222222','드립 커피',9),
         ('G33333333','계란 60구',5),('G44444444','계란 20구',9),('G55555555','백미',0)]
    catalog=[{'sku':s,'name':name,'kind':'food','shelf_hours':96} for s,name,_ in rec]
    count={s:c for s,_,c in rec}
    rows=[{'ts':now-i,'task':str(i),'status':'missing',
           'text':'G11111111 계란 커피 G55555555 재고',
           'rule_items':[{'label':'계란'},{'label':'커피'}]} for i in range(3)]
    options=offers(rows,catalog,set(count),count,{'G44444444'},set(),{},now)
    assert [(r['sku'],r['signal'],r['qty']) for r in options]==[
      ('G11111111','sku',2),('G22222222','keyword',2)]
    assert 'SKU-first' in run({},kit)['mode']

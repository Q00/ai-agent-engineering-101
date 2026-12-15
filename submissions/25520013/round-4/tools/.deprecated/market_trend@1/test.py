def test(run,kit):
    import time
    now=int(time.time()); ev=[]
    for i,a in enumerate([100,200,300,400]): ev.append({'seq':i+1,'ts':now,'kind':'settle','data':{'sku':'GF','grade':'A','amount':a}})
    for i,a in enumerate([300,100,200]): ev.append({'seq':i+5,'ts':now,'kind':'settle','data':{'sku':'GF','grade':'B','amount':a}})
    x=run({'dry':True,'fixture':{'events':ev,'catalog':{'GF':{'kind':'food','name':'식품','list_price':5000}},'old':{'counts':{'OLD':[now]},'amounts':{}}}},kit)
    assert x['cursor']==7 and 'OLD' in x['counts'] and x['top'][0]['sku']=='GF'
    assert x['prices']['GF']['A']=={'median':250,'p25':125.0,'n':4} and x['prices']['GF']['B']['p25']==100 and x['prices']['GF']['B']['n']==3
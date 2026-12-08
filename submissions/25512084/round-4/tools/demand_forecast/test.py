def test(run,kit):
    import json,time,os
    now=time.time();S={'settlements':[]}
    seq=0
    for b in ['u1','u2','u3']:
        for i in range(4):
            seq+=1;S['settlements'].append({'seq':seq,'buyer_id':b,'sku':'G1','product_name':'국산 쌀 2kg','grade':'B','amount':5000,'timestamp':now-(100-i*20)*3600})
    for i in range(3):
        seq+=1;S['settlements'].append({'seq':seq,'buyer_id':'u9','sku':'G2','product_name':'계란 20구','grade':'C','amount':4000,'timestamp':now-(90-i*30)*3600})
    os.makedirs('data',exist_ok=True);json.dump(S,open('data/_dfh.json','w'))
    r=run({'history_path':'data/_dfh.json','top':10},kit)
    assert r['records']==15,r['records']
    assert r['sku_ranking'][0]['sku']=='G1',r['sku_ranking']
    h=r['holdout']
    assert h['individual']['n']>0 and h['pop_base']['n']>0,h
    assert r['sku_ranking'][0]['p_sum']>0

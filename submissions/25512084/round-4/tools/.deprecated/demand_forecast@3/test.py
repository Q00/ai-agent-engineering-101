import json,os,time

def test(run,kit):
    os.makedirs('data',exist_ok=True); now=time.time()
    S={'settlements':[]}
    for i in range(5):
        S['settlements'].append({'seq':i+1,'buyer_id':'김테스트-0001','sku':'G1111aaaa','product_name':'국산 쌀 2kg','grade':'B','amount':5000.0,'timestamp':now-(48-i*10)*3600})
    for i in range(3):
        S['settlements'].append({'seq':100+i,'buyer_id':'이테스트-0002','sku':'G2222bbbb','product_name':'신선 두부','grade':'A','amount':4000.0,'timestamp':now-(40-i*12)*3600})
    S['settlements'].append({'seq':999,'buyer_id':'synthetic-testbuyer','sku':'GX','product_name':'x','amount':1,'timestamp':now})
    json.dump(S,open('data/_df_test.json','w',encoding='utf-8'),ensure_ascii=False)
    r=run({'history_path':'data/_df_test.json','holdout':1,'top':10},kit)
    assert r['records']==8,r['records']
    assert r['validation']['predictions']>=1
    assert 'individual_median_model' in r['validation'] and 'popularity_baseline' in r['validation']
    assert r['product_ranking'][0]['sku'] in ('G1111aaaa','G2222bbbb')
    assert r['product_ranking'][0]['name']!=''

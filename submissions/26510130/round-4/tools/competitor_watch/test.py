def test(run,kit):
 s=run.__globals__['summarize'];now=100000
 e=[{'kind':'settle','ts':now-1,'data':{'sku':'x','shop':'a','amount':100,'warranty_hours':24}},{'kind':'settle','ts':now-2,'data':{'sku':'x','shop':'a','amount':120,'warranty_hours':0}},{'kind':'settle','ts':now-3,'data':{'shop':'b','sealed':'x'}}]
 d,n=s(e,[{'sku':'x','grade':'B','expires_at':now+100000}],now)
 assert n==1 and d['x']['fresh_count']==1 and d['x']['top_sellers'][0]['median_price']==110 and d['x']['top_sellers'][0]['median_warranty_hours']==12

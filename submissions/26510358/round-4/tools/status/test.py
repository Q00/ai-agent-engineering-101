def test(run,k):
 n=1795873000
 row={'kind':'settle','seq':7,'ts':n-50,'data':{'shop':k.name}}
 a={'now':n,'fixture':{'/api/inventory':{'balance':4700000,'units':[{'sku':'egg','cost':3200,'kind':'food','expires_at':n+100},{'sku':'tea','cost':2000,'kind':'food','expires_at':n+50000},{'sku':'sold','cost':900,'sold':True}]},'/api/restock':{'open':False,'opens_at':n+300},'/api/ledger?after=-5000':{'entries':[row,{'kind':'settle','seq':8,'ts':n-30,'data':{'shop':'other'}}]},'/api/ledger?after=8':{'entries':[]}},'files':{'harness_check.json':{'at':'now','problems':['blank']},'agent_limits.json':{'max_pay_per_call':10000},'owner_limits.json':{'min_balance':3500000}},'customers':[{'at':n,'text':'계란 주세요','response_data':{'checkout_jwt':'sample'}},{'at':n,'text':'정산','data':{'tx_hash':'sample'}},{'at':n,'text':'연결점검'}]}
 r=run(a,k);assert r['ok'] and [r[x] for x in ('m','i','c','s','today')]==[2,1,1,1,1],r
 assert r['book']==-294800 and r['stock']=={'lines':2,'units':2,'cost':5200,'expires_12h':1}
 assert r['problems']==['blank'] and r['ceilings']['min_balance']==3500000 and r['supply']['opens_at']==n+300
 a['fixture']['/api/ledger?after=-5000']['entries'][0]['data']={'shop_wallet':'0xABC'}
 old=k.address
 k.address=lambda role:'0xABC'
 r=run(a,k);assert r['today']==1 and r['s']==1
 del a['fixture']['/api/ledger?after=8'];r=run(a,k);assert not r['ok'] and r['m'] is None and r['credits']==4700000

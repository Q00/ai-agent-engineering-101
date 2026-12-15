import time
def test(run,kit):
 n=time.time();U='https://x.trycloudflare.com'
 def r(s,k,d):return {'seq':s,'round':4,'ts':n-100,'kind':k,'data':d}
 rows=[r(1,'grant',{'shop':'A','credits':1000}),r(2,'grant',{'shop':'B','credits':1000}),r(3,'join',{'name':'B','url':U}),
  r(4,'supply',{'shop':'A','qty':2,'total':100,'units':['a1','a2']}),r(5,'supply',{'shop':'B','qty':2,'total':100,'units':['b1','b2']}),
  r(6,'settle',{'shop':'https://market.ourolabs.ai/shop/A','unit':'a1','amount':80,'shop_fee':10,'sku':'X','grade':'B'}),
  r(7,'settle',{'shop':U+'/','unit':'b1','amount':70,'shop_fee':10,'sku':'X','grade':'A'}),
  r(8,'expire',{'shop':'A','units':['a2'],'cost':50}),r(9,'order',{'order':'o1'})]
 x=run({'test_rows':rows,'test_now':n},kit)
 f={y['shop']:y for y in x['fin']}
 assert x['fin'][0]['shop']=='B' and f['B']['cash']==960 and f['B']['stock']==50 and f['B']['pl']==10, x
 assert f['A']['cash']==970 and f['A']['stock']==0 and f['A']['pl']==-30 and f['A']['expired']==50, x
 s={y['shop']:y for y in x['share24']['shops']}
 assert x['share24']['sales']==2 and s['A']['amt_pct']==0.533 and x['seq']==9, x
 assert s['A']['skus']==1 and s['A']['price_ratio']==1.07 and s['B']['price_ratio']==0.93, s
 assert run({'test_rows':rows,'test_cache':{'seq':9,'K':{},'P':{}},'test_now':n},kit)['fin']==[]
 g=[r(10+i,'settle',{'shop':'https://market.ourolabs.ai/shop/kcwarni-mart','amount':p,'shop_fee':1,'sku':'Y','grade':q,'name':'계란 20구'}) for i,(p,q) in enumerate([(90,'A'),(100,'A'),(110,'A'),(60,'C')])]
 x=run({'test_rows':rows+g,'test_now':n,'test_asks':[{'time':n-9,'sku':'Y'},{'time':n-9,'sku':'Y'},{'time':n-9,'sku':'none','text':'칫솔 있나요'},{'time':n-9,'sku':'defer'}]},kit)
 d=x['demand24'][0]
 assert d['sku']=='Y' and d['n']==4 and d['med']==95 and d['grade']=={'A':100} and d['name']=='계란 20구', d
 assert x['busy_kst'][0]==[time.gmtime(n-100+32400).tm_hour,6], x['busy_kst']
 a=x['asks24'];assert a['top'][0]=={'sku':'Y','name':'계란 20구','asks':2,'our_sales':4} and a['none']==1 and a['none_last']==['칫솔 있나요'], a
 M='kcwarni-mart'
 q=[r(30,'supply',{'shop':M,'sku':'Y','qty':2,'total':100,'units':['y1','y2']}),r(31,'supply',{'shop':'A','sku':'Y','qty':2,'total':80,'units':['y3','y4']}),
  r(32,'expire',{'shop':M,'units':['y2'],'skus':['Y'],'cost':50}),r(33,'supply',{'shop':'A','sku':'Z','qty':10,'total':100,'units':['z%d'%i for i in range(10)]}),
  r(34,'expire',{'shop':'A','units':['z%d'%i for i in range(5)],'skus':['Z']*5,'cost':50})]
 x=run({'test_rows':rows+g+q,'test_now':n},kit)
 y=x['supply'][0]
 assert y['sku']=='Y' and y['cost_med24']==45 and y['cost_min24']==40 and y['sup']==4 and y['waste']==0.25 and y['our_sup']==2 and y['our_waste']==0.5, y
 assert [b['sku'] for b in x['waste_bad']]==['Z'] and x['waste_bad'][0]['waste']==0.5, x['waste_bad']
 M2='https://me.x'
 z=[r(40,'join',{'name':M,'url':M2}),r(41,'settle',{'order':'o9','shop':M2+'/','sealed':'h'}),r(42,'settle',{'order':'o8','shop':U,'sealed':'h2'})]
 x=run({'test_rows':rows+z,'test_now':n,'test_sealed':{'41':{'shop':M2,'unit':'m1','amount':500,'shop_fee':5,'sku':'Y','grade':'B'}}},kit)
 s={y['shop']:y for y in x['share24']['shops']}
 assert x['share24']['sales']==3 and s[M]['n']==1 and s['B']['n']==1, x['share24']
 bd={'shops':[{'name':'S%d'%i,'rank':i} for i in range(1,13)]+[{'name':'kcwarni-mart','rank':13},{'name':'Z','rank':None}]}
 shops=[{'name':'S%d'%i,'pubkey':'0x%d'%i} for i in range(1,13)]+[{'name':'kcwarni-mart','pubkey':'0xme'}]
 bal=lambda a:{'0x1':6000000,'0x10':5000000,'0x12':4800000,'0xme':2300000}.get(a,0)
 x=run({'test_rows':rows,'test_now':n,'test_board':bd,'test_shops':shops,'test_bal':bal},kit)
 b=x['board']
 assert b['rank']==13 and b['of']==13 and b['balance']==2300000 and b['rank1']=={'name':'S1','rank':1,'balance':6000000} and b['rank10']['name']=='S10' and b['gap10']==2700000 and b['above']=={'name':'S12','rank':12,'balance':4800000}, b
 x=run({'test_rows':rows,'test_now':n,'test_board':{'shops':[]},'test_shops':shops,'test_bal':bal},kit)
 assert x['board']=={'error':'not on the board'} and x['fin'], x['board']
 def boom(a):raise ValueError('rpc down')
 x=run({'test_rows':rows,'test_now':n,'test_board':bd,'test_shops':shops,'test_bal':boom},kit)
 assert 'error' in x['board'] and 'rpc down' in x['board']['error'] and x['fin'], x['board']
 return True

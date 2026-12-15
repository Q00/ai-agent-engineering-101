def test(run,kit):
 import time
 n=int(time.time()); M='https://<shop-public-url>:8443'
 ev=[{'seq':i+1,'ts':n,'kind':'settle','data':{'sku':'GF','grade':g,'amount':a,'shop':'https://x.trycloudflare.com'}} for i,(g,a) in enumerate([('A',100),('A',200),('A',300),('A',400),('B',300),('B',100),('B',200)])]
 ev+=[{'seq':8,'ts':n,'kind':'settle','data':{'sku':'GF','grade':'A','amount':1,'shop':M}},{'seq':9,'ts':n,'kind':'settle','data':{'sku':'GF','grade':'B','amount':5,'shop':M}}]
 x=run({'dry':True,'fixture':{'events':ev,'catalog':[{'sku':'GF','kind':'food','name':'식품','list_price':5000}],'old':{'counts':{'GF':[n]}}}},kit)
 assert x['cursor']==9 and x['top'][0]['sku']=='GF' and len(x['counts']['GF'])==10
 assert x['prices']['GF']['A']=={'median':250,'p25':125.0,'n':4}
 assert x['prices']['GF']['B']['p25']==100 and x['prices']['GF']['B']['n']==3

_original_test = test
def test(run, kit):
    return _original_test(run.native, kit)

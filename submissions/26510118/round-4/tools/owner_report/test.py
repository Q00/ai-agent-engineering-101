def test(run,kit):
 import os,hashlib
 b=run.__globals__['build'];n=1797188703
 table={'items':[{'sku':'G12345678','target':2}]}; inv={'balance':900,'units':[{'sku':'G12345678','grade':'A'},{'sku':'G12345678','grade':'B'}]}
 r=b(n,table,{'items':[{'word':'책상','asks':3}]},[{'at':n,'order':'o','price':100},{'at':n,'order':'o','price':100}],[{'at':n}],[{'at':n,'state':'stocked','total':50,'goods':40}],[{'id':'m','status':'pending'},{'id':'m','status':'rejected'},{'id':'n','status':'pending'}],[],[{'at':n,'result':'checkout'}],inv,True)
 assert r['cash']==900 and r['stock'][0]['count']==2 and r['stock'][0]['grades']=={'A':1,'B':1}
 assert r['sales_today']=={'count':1,'total':100} and r['checkouts_today']==1 and r['storage_today']==10 and len(r['pending_requests'])==1 and r['orders_today']=={'checkout':1}
 empty=b(n,{}, {},[],[],[],[],[],[],None,False)
 assert empty['cash'] is None and empty['stock']==[] and empty['last_meta'] is None and 'orders_today' not in empty
 assert set(['at','cash','cash_source','stock','sales_today','checkouts_today','storage_today','pending_requests','last_meta','demand_top','notes'])<=set(empty)
 p='data/report.json'
 def digest():return hashlib.sha256(open(p,'rb').read()).hexdigest() if os.path.exists(p) else None
 before=digest();out=run({'dry_run':True},kit);assert out['ok'] and out['dry_run'] and digest()==before

def test(run,kit):
 a=run.__globals__['analyze'];t=100000
 es=[{'seq':1,'ts':t-1,'kind':'settle','data':{'shop':'kingsssik','unit':'u1'}},{'seq':2,'ts':t-2,'kind':'settle','data':{'shop':'kingsssik','unit':'u1'}},{'seq':3,'ts':t-3,'kind':'settle','data':{'shop':'kingsssik'}},{'seq':4,'ts':t-4,'kind':'broken','data':{'shop':'kingsssik'}},{'seq':5,'ts':t-5,'kind':'settle','data':{'shop':'other','unit':'u1'}}]
 x=a(es,set(),t,6)
 assert x['settles']==3 and len(x['duplicates'])==1 and len(x['missing_unit'])==1 and len(x['broken'])==1

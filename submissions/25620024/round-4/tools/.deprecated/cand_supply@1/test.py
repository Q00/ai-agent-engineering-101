def test(run,kit):
 f=run.__globals__['reconcile_purchases']
 e=[{'kind':'supply','ts':10,'seq':1,'data':{'shop':'s','tx_hash':'0xA','total':5}},{'kind':'supply','ts':10,'seq':2,'data':{'shop':'s','tx_hash':'0xB','total':7}}]
 b=[{'type':'supply','status':'bought','ts':10,'tx_hash':'0xa','credits':5},{'type':'supply','status':'bought','ts':10,'tx_hash':'0xa','credits':5},{'type':'supply','status':'bought','ts':10,'credits':3}]
 r=f(e,b,'s',0,20)
 assert r['market_count']==2 and r['book_count']==3 and len(r['duplicates'])==1 and len(r['market_only'])==1 and len(r['unidentified'])==1

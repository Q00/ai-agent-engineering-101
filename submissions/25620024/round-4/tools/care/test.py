def test(run,kit):
 g=run.__globals__; find=g['find_sale']; judge=g['judge']
 e=[{'kind':'settle','ts':1,'data':{'shop':'https://ours/','order':'o','tx_hash':'0xabc','unit':'u','buyer':'b','amount':20000}}]
 s=find(e,['https://ours'],'o'); assert s and s['amount']==20000
 assert find(e,['https://ours/'],'0xabc')['order']=='o'
 assert find(e,['https://other'],'o') is None
 assert judge(s,[],'wrong',1000)[0]=='reject'
 assert judge(s,[{'type':'refund','order':'o'}],'b',1000)[0]=='reject'
 assert judge(dict(s,amount=40000),[],'b',1000)[0]=='needs_hq'
 assert judge(s,[],'b',1000)[0]=='auto'
 assert judge(s,[{'type':'refund','order':'other','amount':90000,'ts':999}],'b',1000)[0]=='needs_hq'
 assert run({'op':'bogus'},kit)['ok'] is False

import json, pathlib

def test(run,kit):
 me=kit.address('shop'); pathlib.Path('state/refunds.test.json').unlink(missing_ok=True)
 r=run({'order':'o-000000000000','max_pages':2},kit); assert r['ok'] is False and r['why']
 payer='0x'+'ab'*20; settle={'order':'o-t1','amount':20900,'shop_fee':419,'warranty_hours':24,'tx_hash':'0x01'}; sim={'settle':settle,'broken':{'order':'o-t1','hours_after_sale':.2},'tx':{'hash':'0x01','to':me,'from':payer},'receipt':{'status':'0x1'},'balance':5000000}
 ok=run({'order':'o-t1','simulate':sim},kit); assert ok['ok'] and ok['sent'] and ok['refund']==20900 and ok['to']==payer
 again=run({'order':'o-t1','simulate':sim},kit); assert not again['ok'] and 'already' in again
 assert not run({'order':'o-t2','simulate':dict(sim,broken={'hours_after_sale':30})},kit)['ok']; assert not run({'order':'o-t3','simulate':sim,'customer_address':'0x'+'cd'*20},kit)['ok']; assert not run({'order':'o-t4','simulate':dict(sim,tx={'hash':'0x01','to':'0x'+'ef'*20,'from':payer})},kit)['ok']
 pol={'active':True,'skus':['S1'],'within_hours':24,'max_amount':10000,'max_count':1}
 st=dict(settle,order='o-s1',sku='S1',amount=2500,shop_fee=235,buyer='손님1',ts=1000); ss=dict(sim,settle=st,broken=None)
 r1=run({'order':'o-s1','simulate':ss,'reason':'satisfaction','policy':pol,'_now':2000},kit); assert r1['ok'] and r1['sent'], r1
 r2=run({'order':'o-s2','simulate':dict(ss,settle=dict(st,order='o-s2',buyer='손님2')),'reason':'satisfaction','policy':pol,'_now':2000},kit); assert not r2['ok'], r2
 assert not run({'order':'o-s3','simulate':dict(ss,settle=dict(st,order='o-s3',sku='X')),'reason':'satisfaction','policy':dict(pol,max_count=9),'_now':2000},kit)['ok']
 assert not run({'order':'o-s4','simulate':dict(ss,settle=dict(st,order='o-s4',buyer='손님4')),'reason':'satisfaction','policy':dict(pol,max_count=9),'_now':1000+25*3600},kit)['ok']
 h='0x'+'aa'*32; od={'order':'o-u1','buyer':'손님9','ts':5000}; utx={'hash':h,'to':me,'from':payer,'value':hex(4781*10**15),'blockNumber':'0x1'}
 us={'order':od,'settle':None,'used':None,'tx':utx,'receipt':{'status':'0x1'},'balance':5000000,'block_ts':5010,'credit_wei':10**15}
 u1=run({'order':'o-u1','reason':'unsettled','tx_hash':h,'simulate':us},kit); assert u1['ok'] and u1['sent'] and u1['refund']==4781 and u1['to']==payer, u1
 assert not run({'order':'o-u2','reason':'unsettled','tx_hash':h,'simulate':dict(us,order=dict(od,order='o-u2'))},kit)['ok']           # same tx: never twice
 h2='0x'+'bb'*32
 assert not run({'order':'o-u3','reason':'unsettled','tx_hash':h2,'simulate':dict(us,order=dict(od,order='o-u3'),tx=dict(utx,hash=h2),settle={'order':'o-u3'})},kit)['ok']   # settled: not this path
 assert not run({'order':'o-u4','reason':'unsettled','tx_hash':h2,'simulate':dict(us,order=dict(od,order='o-u4'),tx=dict(utx,hash=h2),used={'order':'o-x'})},kit)['ok']   # tx paid another sale
 assert not run({'order':'o-u5','reason':'unsettled','tx_hash':h2,'simulate':dict(us,order=dict(od,order='o-u5'),tx=dict(utx,hash=h2,to='0x'+'ef'*20))},kit)['ok']     # not to us
 assert not run({'order':'o-u6','reason':'unsettled','tx_hash':h2,'simulate':dict(us,order=dict(od,order='o-u6'),tx=dict(utx,hash=h2),block_ts=5000+7200)},kit)['ok']  # far from the order
 assert not run({'order':'o-u7','reason':'unsettled','tx_hash':h2,'simulate':dict(us,order=None,tx=dict(utx,hash=h2))},kit)['ok']                 # no order row
 g1=run({'order':'o-g1','simulate':dict(sim,settle=dict(settle,order='o-g1')),'_gate':True,'approved':{}},kit); assert not g1['ok'] and not g1['sent'] and 'approval' in g1['why'][0], g1   # 12-03: nothing goes out without the person's list
 g2=run({'order':'o-g2','simulate':dict(sim,settle=dict(settle,order='o-g2')),'approved':{'o-g2':20900}},kit); assert g2['ok'] and g2['sent'], g2
 sa=dict(sim,settle=dict(settle,order='o-a1',amount=1657,warranty_hours=0),broken=None)
 a1=run({'order':'o-a1','reason':'approved','approved':{'o-a1':1657},'simulate':sa},kit); assert a1['ok'] and a1['sent'] and a1['refund']==1657, a1
 assert not run({'order':'o-a2','reason':'approved','approved':{'o-a1':1657},'simulate':dict(sa,settle=dict(sa['settle'],order='o-a2'))},kit)['ok']   # not on the list
 assert not run({'order':'o-a3','reason':'approved','approved':{'o-a3':1000},'simulate':dict(sa,settle=dict(sa['settle'],order='o-a3'))},kit)['ok']   # over the approved amount
 pa=run({'order':'o-pa','reason':'approved','approved':{'o-pa':{'amount':1000,'partial':True}},'simulate':dict(sa,settle=dict(sa['settle'],order='o-pa'))},kit); assert pa['ok'] and pa['sent'] and pa['refund']==1000, pa   # 12-10: partial refund the person set
 s5=dict(sim,settle=dict(settle,amount=1500000,shop_fee=15210)); big=run({'order':'o-t5','simulate':s5},kit); assert not big['ok'] and big['ask_person']; assert run({'order':'o-t5','simulate':s5,'person_approved':True},kit)['ok']; pathlib.Path('state/refunds.test.json').unlink(missing_ok=True); return 'ok'

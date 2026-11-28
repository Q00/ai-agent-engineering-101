import json, pathlib

def test(run,kit):
 me=kit.address('shop'); pathlib.Path('state/refunds.test.json').unlink(missing_ok=True)
 r=run({'order':'o-000000000000','max_pages':2},kit); assert r['ok'] is False and r['why']
 payer='0x'+'ab'*20; settle={'order':'o-t1','amount':20900,'shop_fee':419,'warranty_hours':24,'tx_hash':'0x01'}; sim={'settle':settle,'broken':{'order':'o-t1','hours_after_sale':.2},'tx':{'hash':'0x01','to':me,'from':payer},'receipt':{'status':'0x1'},'balance':5000000}
 ok=run({'order':'o-t1','simulate':sim},kit); assert ok['ok'] and ok['sent'] and ok['refund']==20481 and ok['to']==payer
 again=run({'order':'o-t1','simulate':sim},kit); assert not again['ok'] and 'already' in again
 assert not run({'order':'o-t2','simulate':dict(sim,broken={'hours_after_sale':30})},kit)['ok']; assert not run({'order':'o-t3','simulate':sim,'customer_address':'0x'+'cd'*20},kit)['ok']; assert not run({'order':'o-t4','simulate':dict(sim,tx={'hash':'0x01','to':'0x'+'ef'*20,'from':payer})},kit)['ok']
 pol={'active':True,'skus':['S1'],'within_hours':24,'max_amount':10000,'max_count':1}
 st=dict(settle,order='o-s1',sku='S1',amount=2500,shop_fee=235,buyer='손님1',ts=1000); ss=dict(sim,settle=st,broken=None)
 r1=run({'order':'o-s1','simulate':ss,'reason':'satisfaction','policy':pol,'_now':2000},kit); assert r1['ok'] and r1['sent'], r1
 r2=run({'order':'o-s2','simulate':dict(ss,settle=dict(st,order='o-s2',buyer='손님2')),'reason':'satisfaction','policy':pol,'_now':2000},kit); assert not r2['ok'], r2
 assert not run({'order':'o-s3','simulate':dict(ss,settle=dict(st,order='o-s3',sku='X')),'reason':'satisfaction','policy':dict(pol,max_count=9),'_now':2000},kit)['ok']
 assert not run({'order':'o-s4','simulate':dict(ss,settle=dict(st,order='o-s4',buyer='손님4')),'reason':'satisfaction','policy':dict(pol,max_count=9),'_now':1000+25*3600},kit)['ok']
 s5=dict(sim,settle=dict(settle,amount=1500000,shop_fee=15210)); big=run({'order':'o-t5','simulate':s5},kit); assert not big['ok'] and big['ask_person']; assert run({'order':'o-t5','simulate':s5,'person_approved':True},kit)['ok']; pathlib.Path('state/refunds.test.json').unlink(missing_ok=True); return 'ok'

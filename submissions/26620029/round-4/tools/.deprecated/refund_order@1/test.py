import json, pathlib

def test(run,kit):
 me=kit.address('shop'); pathlib.Path('state/refunds.test.json').unlink(missing_ok=True)
 r=run({'order':'o-000000000000','max_pages':2},kit); assert r['ok'] is False and r['why']
 payer='0x'+'ab'*20; settle={'order':'o-t1','amount':20900,'shop_fee':419,'warranty_hours':24,'tx_hash':'0x01'}; sim={'settle':settle,'broken':{'order':'o-t1','hours_after_sale':.2},'tx':{'hash':'0x01','to':me,'from':payer},'receipt':{'status':'0x1'},'balance':5000000}
 ok=run({'order':'o-t1','simulate':sim},kit); assert ok['ok'] and ok['sent'] and ok['refund']==20481 and ok['to']==payer
 again=run({'order':'o-t1','simulate':sim},kit); assert not again['ok'] and 'already' in again
 assert not run({'order':'o-t2','simulate':dict(sim,broken={'hours_after_sale':30})},kit)['ok']; assert not run({'order':'o-t3','simulate':sim,'customer_address':'0x'+'cd'*20},kit)['ok']; assert not run({'order':'o-t4','simulate':dict(sim,tx={'hash':'0x01','to':'0x'+'ef'*20,'from':payer})},kit)['ok']
 s5=dict(sim,settle=dict(settle,amount=1500000,shop_fee=15210)); big=run({'order':'o-t5','simulate':s5},kit); assert not big['ok'] and big['ask_person']; assert run({'order':'o-t5','simulate':s5,'person_approved':True},kit)['ok']; pathlib.Path('state/refunds.test.json').unlink(missing_ok=True); return 'ok'

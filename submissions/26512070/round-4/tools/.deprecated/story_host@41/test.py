import time,uuid

def test(run,kit):
 s='sku-'+uuid.uuid4().hex;unit='u-'+uuid.uuid4().hex;task='t-'+uuid.uuid4().hex
 inv={'units':[{'unit':unit,'sku':s,'name':'둥굴레차','grade':'C','kind':'food','expires_at':time.time()+10000,'cost':1282}]}
 a={'task_id':task,'text':'둥굴레차 C등급 1,782크레딧','_inventory':inv}
 r=run(a,kit);assert r['state']=='completed' and r['data'].get('checkout_jwt') and r['data']['price']==1782 and r['data']['claim']=='C'
 assert run(a,kit)['data']['unit']==unit
 b=run({'task_id':'new-'+task,'text':'둥굴레차 결제서','data':{'original_task':task},'_inventory':inv},kit);assert b['data']['task']==task
 c=run({'task_id':'other-'+task,'text':'둥굴레차 B등급','_inventory':inv},kit);assert c['state']=='input_required'
 s2='sku-'+uuid.uuid4().hex;unit2='u-'+uuid.uuid4().hex;task2='t-'+uuid.uuid4().hex
 inv2={'units':[{'unit':unit2,'sku':s2,'name':'취나물','grade':'C','kind':'food','expires_at':time.time()+10000,'cost':1282}]}
 d=run({'task_id':task2,'text':'취나물 있나요? 조건 괜찮으면 결제서 부탁해요','_inventory':inv2},kit)
 assert d['state']=='completed' and d['data']['item']==s2 and d['data']['claim']=='C' and d['data']['task']==task2
 s3='sku-'+uuid.uuid4().hex; t3='t-'+uuid.uuid4().hex
 cheap='cheap-'+uuid.uuid4().hex; expensive='expensive-'+uuid.uuid4().hex
 units=[{'unit':expensive,'sku':s3,'name':'시험차','grade':'B','kind':'food','expires_at':time.time()+10000,'cost':3000},{'unit':cheap,'sku':s3,'name':'시험차','grade':'C','kind':'food','expires_at':time.time()+10000,'cost':1000}]
 r=run({'task_id':t3,'data':{'sku':s3},'_inventory':{'units':units}},kit)
 assert r['state']=='completed' and r['data']['unit']==cheap and r['data']['price']==1500
 r=run({'task_id':'next-'+t3,'data':{'acceptable':[s3]},'_inventory':{'units':units}},kit)
 assert r['state']=='completed' and r['data']['unit']==expensive


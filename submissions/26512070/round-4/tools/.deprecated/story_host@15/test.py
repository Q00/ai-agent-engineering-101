import time,uuid

def test(run,kit):
 s='sku-'+uuid.uuid4().hex;unit='u-'+uuid.uuid4().hex;task='t-'+uuid.uuid4().hex
 inv={'units':[{'unit':unit,'sku':s,'name':'둥굴레차','grade':'C','kind':'food','expires_at':time.time()+10000,'cost':1282}]}
 a={'task_id':task,'text':'둥굴레차 C등급 1,782크레딧','_inventory':inv}
 r=run(a,kit);assert r['state']=='completed' and r['data']['price']==1782 and r['data']['claim']=='C'
 assert run(a,kit)['data']['unit']==unit
 b=run({'task_id':'new-'+task,'text':'둥굴레차 결제서','data':{'original_task':task},'_inventory':inv},kit);assert b['data']['task']==task
 c=run({'task_id':'other-'+task,'text':'둥굴레차 B등급','_inventory':inv},kit);assert c['state']=='input_required'

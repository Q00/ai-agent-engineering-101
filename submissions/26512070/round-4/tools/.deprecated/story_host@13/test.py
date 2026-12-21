import uuid,time

def test(run,kit):
 x=uuid.uuid4().hex;u='unit-'+x;t='task-'+x
 inv={'units':[{'unit':u,'sku':'egg','name':'한계란 무항생제 유정란 20구','category':'식품>계란/유제품>계란','kind':'food','grade':'C','expires_at':int(time.time())+86400,'cost':1000}]}
 a={'text':'유정란 20구 있나요?','task_id':t,'_inventory':inv}
 r=run(a,kit);assert r['state']=='completed' and r['data']['item']=='egg' and r['data']['unit']==u and r['data']['private'] and r['data']['price']==1500
 r2=run(a,kit);assert r2['data']['unit']==u and r2['state']=='completed'
 assert run({'text':'알 수 없는 물건','task_id':'unknown-'+x,'_inventory':inv},kit)=={'defer':True}
 assert '없어요' in run({'text':'비타민 있나요','task_id':'vit-'+x,'_inventory':inv},kit)['reply']
 assert run({'text':'유정란','task_id':'other-'+x,'_inventory':inv},kit)['state']=='input_required'

def test(run, kit):
 r=run({},kit)
 assert 'paused' in r and 'exists' in r and 'state' in r and 'can_evaluate' in r and 'allow_skus' in r
 priority=['G35745411','G00b8acf0','G35745411','invalid','Gab7c8b3d']
 ordered=run({'mode':'test_document','document':{'paused':True,'allow_skus':priority}},kit)
 assert ordered['allow_skus']==['G35745411','G00b8acf0','Gab7c8b3d'],ordered
 assert ordered['next_action']['args']['skus']==ordered['allow_skus'],ordered
 frozen={'paused':True,'hard_freeze':True,'release_after_verified_sale_at':100,'allow_skus':['G35745411']}
 assert run({'mode':'test_document','document':frozen,'entries':[]},kit)['state']=='hard_frozen'
 assert run({'mode':'test_document','document':frozen,'entries':[{'settled':True,'settled_at':100}]},kit)['state']=='hard_frozen'
 released=run({'mode':'test_document','document':frozen,'entries':[{'settled':True,'settled_at':101}]},kit)
 assert released['state']=='restricted' and released['can_evaluate'] is True
 commit={'state':'committed','sku':'G159be1f8','received_at':110}
 assert run({'mode':'test_document','document':frozen,'entries':[{'settled':True,'settled_at':120,'sku':'G35745411'}],'last_commit':commit},kit)['state']=='hard_frozen'
 cycle=run({'mode':'test_document','document':frozen,'entries':[{'settled':True,'settled_at':111,'sku':'G159be1f8'}],'last_commit':commit},kit)
 assert cycle['state']=='restricted' and cycle['can_evaluate'] is True

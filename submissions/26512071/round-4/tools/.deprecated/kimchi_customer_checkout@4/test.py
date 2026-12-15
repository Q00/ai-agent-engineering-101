def test(run,kit):
 class K:
  testing=True
 assert run({'data':{'sku':'G02f9f99c','qty':1},'task_id':'t'},K())['reason']=='testing_not_allowed'
 assert run({'data':{'sku':'bad','qty':1},'task_id':'t'},K())['reason']=='testing_not_allowed'

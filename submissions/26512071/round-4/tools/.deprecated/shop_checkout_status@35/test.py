def test(run,kit):
 class K:
  testing=False
 assert run({'text':'김치 구매','data':{'sku':'G02f9f99c','intent':'buy'},'task_id':'t'},type('T',(),{'testing':True})())['testing']
 assert run({'text':'G02f9f99c 가격 정보만','data':{'sku':'G02F9F99C'}},K())['sku']=='G02f9f99c'
 assert run({'text':'G02f9f99c G0026722f 정보만'},K())['state']=='input_required'

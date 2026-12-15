def test(run,kit):
 import time
 now=int(time.time())
 mock={'inventory':[{'sku':'G100','unit':'u1','grade':'A','cert':'c1','cost':1000,'expires_at':now+7200}],'offers':{},'issued':[],'card':{'products':[{'sku':'G100','name':'테스트쌀','price':2000}]}}
 bought=run({'text':'구매할게요','task_id':'t1','history':[{'you':'테스트쌀은 2,000원입니다.'}],'_mock':mock},kit)
 assert bought['state']=='input_required' and bought['data']['checkout_jwt']
 inquiry=run({'text':'테스트쌀 가격이 얼마인가요?','task_id':'t2','history':[],'_mock':mock},kit)
 assert inquiry=={'defer':True}

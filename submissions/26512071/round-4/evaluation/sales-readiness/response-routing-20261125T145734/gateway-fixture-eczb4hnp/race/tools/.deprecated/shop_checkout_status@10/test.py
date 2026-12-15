def test(run,kit):
 import os
 root=os.path.join('evaluation','sales-readiness','checkout-fixture-v4');os.makedirs(root,exist_ok=True)
 old=os.getcwd();os.chdir(root)
 try:
  r=run({'text':'G0026722f checkout 방법?','data':{'sku':'G0026722f'},'task_id':'q'},kit)
  assert r.get('state')=='input_required'
  r=run({'text':'G0026722f 구매하지마세요','data':{'sku':'G0026722f'},'task_id':'q2'},kit)
  assert r.get('state')=='input_required'
  r=run({'text':'G0026722f 구매합니다','data':{'sku':'G00000000'},'task_id':'q3'},kit)
  assert r.get('state')=='rejected' and r.get('reason')=='task_sku_mismatch'
  r=run({'text':'G0026722f 구매합니다','data':{'sku':'G0026722f'},'task_id':'q4'},kit)
  assert r.get('state')=='rejected'
 finally: os.chdir(old)

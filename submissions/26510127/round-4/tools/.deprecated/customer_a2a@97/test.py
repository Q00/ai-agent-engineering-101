import re
def test(run,kit):
 assert kit.testing
 x=run({'text':'키친타올 있나요?','data':{},'claimed_from':'','task_id':'a','context_id':'b','history':[]},kit)
 assert 'reply' in x
 m=re.search(r'\(([A-Za-z0-9]+)\)',x['reply'])
 if m:
  y=run({'text':m.group(1)+' 결제할게요','data':{},'claimed_from':'','task_id':'c','context_id':'d','history':[]},kit)
  assert y.get('data',{}).get('checkout_jwt') and y['state']=='completed'
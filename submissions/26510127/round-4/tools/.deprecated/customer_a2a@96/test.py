import re

def test(run,kit):
 assert kit.testing
 first=run({'text':'커튼 있나요?','data':{},'claimed_from':'','task_id':'t','context_id':'c','history':[]},kit)
 assert isinstance(first,dict) and 'reply' in first
 m=re.search(r'\(([A-Za-z0-9]+)\)',first['reply'])
 if m:
  out=run({'text':m.group(1)+' 결제할게요','data':{},'claimed_from':'','task_id':'t2','context_id':'c','history':[]},kit)
  assert 'data' in out and 'checkout_jwt' in out['data']
  assert out['state']=='completed'

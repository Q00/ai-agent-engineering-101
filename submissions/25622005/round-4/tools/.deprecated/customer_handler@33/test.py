import os,tempfile

def test(run,kit):
 with tempfile.TemporaryDirectory() as d:
  old=os.getcwd(); os.chdir(d)
  try:
   assert not os.path.exists('owner_policy.json')
   assert run({'text':'계란 가격이 어떻게 되나요?'},kit).get('state')=='input_required'
   assert run({'text':'생수를 한 팩 살게요'},kit).get('state')=='completed'
   assert run({'text':'사과 얼마예요?'},kit).get('state')=='input_required'
   assert run({'text':'계란 소비기한이 언제까지인가요?'},kit).get('defer') is True
   assert run({'text':'사과 결제 안내 보내주세요'},kit).get('state')=='completed'
   assert run({'text':'생수 할인해 주세요'},kit).get('defer') is True
   r=run({'text':'8,390원 조건으로 살게요, 결제서 보내 주세요'},kit)
   assert r.get('state')=='completed'
   assert not os.path.exists('owner_policy.json')
  finally: os.chdir(old)
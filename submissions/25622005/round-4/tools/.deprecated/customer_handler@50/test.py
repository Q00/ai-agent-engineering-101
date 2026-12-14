def test(run,kit):
 for text in ('국내산 부추 있나요','소포장 두유 있나요'):
  r=run({'text':text,'task_id':'test-task'},kit)
  assert isinstance(r,dict) and 'reply' in r and 'data' not in r, (text,r)
  assert r.get('state')=='input_required'

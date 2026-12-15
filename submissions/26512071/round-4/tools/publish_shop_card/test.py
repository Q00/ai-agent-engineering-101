def test(run,kit):
 assert run({},kit)=={'ok':True,'testing':True}
 class K:
  testing=False
 class Net:
  def get(self,*a,**k): raise AssertionError('network attempted')
 g=run.__globals__; oldc=g['C']; oldh=g['httpx']
 try:
  g['C']='__nonexistent_card_publisher_test__'; g['httpx']=Net()
  assert run({},K())=={'ok':False,'error':'source_mismatch'}
 finally:
  g['C']=oldc; g['httpx']=oldh

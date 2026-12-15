import httpx,time
class _R:
 def __init__(s,u):s.u=u
 def json(s):return {'units':s.u}
def test(run,kit):
 now=time.time()
 base=dict(cost=8000,list_price=0,kind='food',supplied_at=now,grade='B')
 pringles=dict(base,sku='G1',name='프링글스 오리지널',unit='u1',id='u1',expires_at=now+86400*5)
 gogo=dict(base,sku='G2',name='고구마스틱 500g 대용량과자',unit='u2',id='u2',expires_at=now+86400*5)
 curtain=dict(cost=0,list_price=90000,kind='goods',supplied_at=now,grade='A',sku='G000f6cda',name='커튼 레이스',unit='u3',id='u3',expires_at=None)
 real=httpx.get
 def run_with(units,text):
  httpx.get=lambda url,headers=None,timeout=None,**kw:_R(units)
  try:
   return run({'text':text,'claimed_from':'tester','context_id':'t1'},kit)
  finally:
   httpx.get=real
 r1=run_with([pringles,gogo],'고구마스틱 500g 대용량과자 재고 있나요')
 assert '고구마스틱' in r1.get('reply','') and '프링글스' not in r1.get('reply',''), r1
 r2=run_with([pringles],'고구마스틱 500g 대용량과자 재고 있나요')
 assert r2.get('reply','').startswith('찾으시는 물건은 지금 없습니다'), r2
 r3=run_with([curtain],'집에서 마실 커피나 차를 찾고 있습니다. 커피·차 중 있나요')
 assert '커튼' not in r3.get('reply',''), r3
 return True

from logic import issue

def test(run,kit):
 class K:
  name='test'; shop_url='https://test.invalid'
  def sign_jwt(self,p,r):
   assert p['unit']=='u' and r=='shop'; return 'testjwt'
 u=dict(unit='u',kind='food',sku='s',cost=1000,grade='A',expires_at=8000)
 a=dict(price=1300,extra_cost=10,min_hours=1)
 assert issue(a,K(),u,0)['net_profit']==67
 for bad in [dict(a,price=1200),dict(a,min_hours=3)]:
  try: issue(bad,K(),u,0)
  except ValueError: continue
  raise AssertionError('unsafe checkout')
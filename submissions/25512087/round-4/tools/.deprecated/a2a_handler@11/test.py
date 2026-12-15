def test(run,kit):
 class K:
  market='https://market.ourolabs.ai'; testing=True
  def token(self,r): return 'test'
  def address(self,r): return '0xshop'
  def sign_jwt(self,p,r): return 'jwt'
 a=run({'text':'세탁세제'},K()); assert 'checkout_jwt' not in a.get('data',{})
 b=run({'text':'일반 샴푸'},K()); assert 'checkout_jwt' not in b.get('data',{})
 c=run({'text':'생수'},K())
 if '없습니다' not in c.get('reply',''): assert c['data']['checkout_jwt']=='jwt'

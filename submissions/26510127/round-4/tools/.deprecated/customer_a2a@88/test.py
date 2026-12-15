def test(run,kit):
 import httpx
 class R:
  def raise_for_status(self):pass
  def json(self):return {'inventory':[{'sku':'S1','product_name':'카라멜 과자','category':'식품>과자','quantity':2,'list_price':1000,'grade':'A','units':[{'unit_id':'u1','grade':'A','cert':'c1'}]}]}
 old=httpx.get;httpx.get=lambda *a,**k:R()
 class K:
  market='https://market.ourolabs.ai';name='x';shop_url='https://x';testing=True
  def token(self,r):return 't'
  def sign_jwt(self,p,r):assert p['item']=='S1' and p['price']==600 and p['unit']=='u1' and p['cert']=='c1';return 'jwt'
 a=run({'text':'과자 살게'},K());assert a['data']['checkout_jwt']=='jwt';httpx.get=old
import hashlib
from unittest.mock import patch
from logic import price,choose
P={'fixed':dict(retail_cap_pct=100,clear_before_hours=48,late_markdown_hours=40,late_pct_of_retail=80,first_markdown_pct_of_retail=90,fee_flat=210,fee_pct=1,refund_risk_pct=3,holding_bp_per_hour=50,warranty_hours=72,private_sales=True,checkout_unknown_order_seconds=900),'adjustable':dict(first_markdown_hours=24,haggle_pct=80)}
def test(run,kit):
 import logic
 t=1795785100
 u=dict(sku='G59e3e5ff',name='LG 청소기',unit='u',cert='market-cert',kind='goods',category='생활가전>청소기',grade='B',list_price=200000,cost=100000,supplied_at=t-49*3600)
 assert price(u,P,t,None)==160000
 assert price(dict(u,cost=190000),P,t,None) is None
 assert price(u,P,t,100000) is None
 assert price(dict(u,supplied_at=t,grade='A'),P,t,None)==200000
 class K:
  name='Kiro';shop_url='https://shop.test';n=0
  def sign_jwt(self,p,r):
   assert r=='shop' and p['unit']=='u' and p['claim']=='B' and p['private'] is True and p['warranty_hours']==72;self.n+=1;return 'jwt-test'
 k=K();held={};logs=[]
 def save(x):held.update(x)
 with patch.object(logic,'locks',lambda:dict(held)),patch.object(logic,'save',save),patch.object(logic,'add',lambda file,row:logs.append((file,row))):
  assert 'B등급' in choose({'units':[u]},P,'청소기',None,t,False,k,[])['reply'] and k.n==0
  assert choose({'units':[]},P,'청소기',None,t,True,k,[]) is None and k.n==0
  assert choose({'units':[u]},P,'청소기',None,t,True,k,[])['data']['checkout_jwt']=='jwt-test'
  assert held['u']['expires_at']==t+900
  assert choose({'units':[u]},P,'청소기',None,t+1,True,k,[]) is None and k.n==1
  assert logs[0][1]['digest']==hashlib.sha256(b'jwt-test').hexdigest()

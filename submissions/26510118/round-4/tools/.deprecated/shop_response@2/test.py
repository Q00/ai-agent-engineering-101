import asyncio,json,time
from unittest.mock import patch
import httpx
from logic import D,L,handle,price
P={'fixed':{'clear_before_hours':48,'late_markdown_hours':40,'late_pct_of_retail':80,'first_markdown_pct_of_retail':90,'retail_cap_pct':100,'fee_pct':1,'fee_flat':210,'refund_risk_pct':3,'holding_bp_per_hour':50,'warranty_hours':72,'private_sales':True,'checkout_unknown_order_seconds':900},'adjustable':{'first_markdown_hours':24,'haggle_pct':80}}
class K:
 name='Kiro';shop_url='https://test.invalid';count=0
 def token(self,r):assert r=='shop';return 'test'
 def sign_jwt(self,p,r):
  assert r=='shop' and p['unit']=='u' and p['item']=='G4e4eabdb' and p['cert']=={'test':1}
  assert p['price']==649000 and p['claim']==('A' if not self.count else 'B') and p['warranty_hours']==72 and p['private'] is True
  assert json.loads(L.read_text())['u']['expires_at']==p['iat']+900
  self.count+=1;return 'test.jwt.only'
async def scenario(k):
 t=int(time.time());u=dict(unit='u',sku='G4e4eabdb',name='냉장고 298L',kind='goods',category='생활가전>냉장고',cost=440000,list_price=649000,grade='A',supplied_at=t-100,cert={'test':1});d={'units':[u]}
 assert 519200<price({**u,'supplied_at':t-41*3600},P,t,None)<649000
 assert price({**u,'supplied_at':t-48*3600},P,t,None) is None
 def ep(req):
  assert req.url.path=='/api/inventory' and req.headers['authorization']=='Bearer test';return httpx.Response(200,json=d)
 async with httpx.AsyncClient(transport=httpx.MockTransport(ep)) as c:
  async def get(s,**x):return await handle(dict(text=s,**x),k,c)
  assert '식품' in (await get('계란'))['reply']
  for s in ['냉장고 재고 있나요?','구매하겠습니다','냉장고는 안 사겠습니다','냉장고 10만원 구매하겠습니다']:
   assert 'data' not in await get(s)
  assert (await get('G4e4eabdb 구매하겠습니다'))['data']=={'checkout_jwt':'test.jwt.only'}
  assert 'data' not in await get('G4e4eabdb 구매하겠습니다',data={'expires':t-10000})
  u['grade']='B'
  with patch('logic.time.time',return_value=t+905):assert 'data' in await get('G4e4eabdb 결제서 주세요')
  d['units']=[];assert 'data' not in await get('G4e4eabdb 구매하겠습니다')
  assert (await get('이중입금 환불'))=={'defer':True}
 assert k.count==2 and len((D/'checkouts.jsonl').read_text().splitlines())==2
def test(run,kit):
 D.mkdir(exist_ok=True);L.unlink(missing_ok=True);(D/'checkouts.jsonl').unlink(missing_ok=True)
 with patch('logic.policy',return_value=P):asyncio.run(scenario(K()))
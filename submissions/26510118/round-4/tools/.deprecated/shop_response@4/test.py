import asyncio,json,time,uuid
from unittest.mock import patch
import httpx
from logic import BASE,D,handle,price
P={'fixed':dict(retail_cap_pct=100,late_markdown_hours=40,late_pct_of_retail=80,first_markdown_pct_of_retail=90,fee_flat=210,fee_pct=1,refund_risk_pct=3,holding_bp_per_hour=50,clear_before_hours=48,warranty_hours=72,checkout_unknown_order_seconds=900,private_sales=True),'adjustable':dict(first_markdown_hours=24,haggle_pct=80)}
def test(run,kit):
 D.mkdir(exist_ok=True);t=int(time.time());u=dict(sku='G59e3e5ff',name='LG 청소기',kind='goods',category='생활가전>청소기',list_price=195010,cost=118965,supplied_at=t-2,grade='A',unit='test-'+uuid.uuid4().hex,cert='cert');bad={**u,'sku':'Ge4f2abc0','name':'주전자','category':'주방용품>주전자'}
 calls=[];signed=[];stock=[u]
 class K:
  name='Kiro';shop_url='https://shop.example'
  def token(self,r):assert r=='shop';return 'test'
  def sign_jwt(self,p,r):assert r=='shop';signed.append(p);return 'test.jwt.token'
 def http(r):
  calls.append(str(r.url));assert r.method=='GET'
  if str(r.url)==BASE+'catalog':
   assert 'authorization' not in r.headers
   return httpx.Response(200,json={'items':[u,bad]})
  assert str(r.url)==BASE+'inventory' and r.headers['authorization']=='Bearer test'
  return httpx.Response(200,json={'units':stock,'restock':{'open':False,'opens_at':t+600}})
 async def go():
  async with httpx.AsyncClient(transport=httpx.MockTransport(http)) as c:
   async def h(text,data=None):return await handle({'text':text,'data':data},K(),c)
   for text,data in [('Ge4f2abc0은 있나요?',None),('있나요?',{'sku':'Ge4f2abc0'}),('구매하겠습니다',{'sku':'Ge4f2abc0','action':'buy'})]:
    x=await h(text,data);assert x['state']=='completed' and '취급하지' in x['reply'] and 'data' not in x
   assert calls==[BASE+'catalog']*3 and not signed
   assert '찾을 수 없' in (await h('G00000000은 있나요?'))['reply']
   assert '식품은 판매하지' in (await h('계란 있어요?'))['reply']
   assert (await h('이중 입금'))=={'defer':True}
   stock.clear();x=await h('G59e3e5ff 결제서 주세요');assert 'data' not in x and not signed and '다음 도매 창' in x['reply'];stock.append(u)
   x=await h('G59e3e5ff은 있나요?');assert '195,010원' in x['reply'] and 'A등급' in x['reply'] and '72시간' in x['reply'] and 'data' not in x
   x=await h('G59e3e5ff 결제서 주세요',{'sku':'Ge4f2abc0','action':'buy'});assert 'data' not in x and not signed
   x=await h('G59e3e5ff 5만원에 살게요');assert 'data' not in x and not signed
   x=await h('G59e3e5ff 결제서 주세요');assert x['data']['checkout_jwt']=='test.jwt.token'
   p=signed[0];assert p['unit']==u['unit'] and p['price']==195010 and p['claim']=='A' and p['warranty_hours']==72 and p['private'] is True
   lock=json.loads((D/'checkout_locks.json').read_text())[u['unit']];assert lock['checkout_id']==p['id'] and lock['expires_at']==p['iat']+900
   x=await h('',{'sku':'G59e3e5ff','action':'buy'});assert 'data' not in x and len(signed)==1
 with patch('logic.policy',return_value=P),patch('logic.add') as record:
  asyncio.run(go());assert any(c.args[0]=='inquiries.jsonl' for c in record.call_args_list)
 assert price({**u,'supplied_at':t-25*3600},P,t,None)==175509
 assert price({**u,'supplied_at':t-49*3600},P,t,None)>=118965

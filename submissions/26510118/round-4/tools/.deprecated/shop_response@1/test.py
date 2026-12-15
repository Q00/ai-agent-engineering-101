import asyncio,time,json
from unittest.mock import patch
import httpx
from logic import handle,offer

P={'fixed':{'clear_before_hours':48,'late_markdown_hours':40,'late_pct_of_retail':80,'first_markdown_pct_of_retail':90,'retail_cap_pct':100,'fee_pct':1,'fee_flat':210,'refund_risk_pct':3,'holding_bp_per_hour':50,'warranty_hours':72},'adjustable':{'first_markdown_hours':24}}
class K:
 def token(self,r):
  assert r=='shop'
  return 'test'

def test(run,kit):
 t=int(time.time()); u={'unit':'u','sku':'G4e4eabdb','name':'냉장고 298L','category':'생활가전>냉장/냉동고','kind':'goods','grade':'B','supplied_at':t-3600,'cost':270000,'list_price':500000}
 assert offer(u,P,t)==500000
 assert offer({**u,'cost':499000},P,t) is None
 assert offer({**u,'supplied_at':t-48*3600},P,t) is None
 assert '전문점' in run({'text':'계란'},kit)['reply']
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 def call(text,units):
  def h(req):
   assert req.method=='GET' and req.url.path=='/api/inventory' and req.headers['Authorization']=='Bearer test'
   return httpx.Response(200,json={'units':units,'restock':{'open':False,'opens_at':t+300}})
  async def f():
   async with httpx.AsyncClient(transport=httpx.MockTransport(h)) as c: return await handle({'text':text},K(),c)
  with patch('logic.Path.exists',return_value=False),patch('logic.Path.read_text',return_value=json.dumps(P)),patch('logic.note') as n:
   out=asyncio.run(f()); return out,n.call_count
 out,n=call('냉장고 298L 60만원', [u]); assert 'B등급' in out['reply'] and '72시간' in out['reply'] and '270' not in out['reply'] and 'data' not in out and n==0
 out,n=call('냉장고 500L 60만원',[u]); assert '재고가 없습니다' in out['reply'] and 'KST' in out['reply'] and n==1
 out,n=call('냉장고 결제서 주세요',[]); assert 'data' not in out and n==1
 out,n=call('냉장고', [{**u,'category':'주방용품>기타'}]); assert '재고가 없습니다' in out['reply'] and n==1
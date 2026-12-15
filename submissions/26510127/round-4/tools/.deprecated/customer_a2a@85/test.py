import json,sys
class R:
 def __init__(self,x):self.x=x
 def raise_for_status(self):pass
 def json(self):return self.x
class H:
 def __init__(self):self.n=0
 def get(self,*a,**k):
  self.n+=1;return R({'inventory':[{'sku':'S1','name':'테스트 소파','category':'가구>소파','price':1000,'grade':'A','unit_id':'u1','cert':'c1'},{'sku':'S2','name':'테스트 이불','category':'침구>이불','price':500,'grade':'B','unit_id':'u2'}]})
def test(run,kit):
 kit.market='https://market.ourolabs.ai';kit.name='chaewoonee';kit.shop_url='https://shop.example';kit.testing=True;kit.token=lambda r:'t';kit.sign_jwt=lambda p,r:'jwt:'+json.dumps(p,ensure_ascii=False,sort_keys=True);h=H()
 class X:get=h.get
 sys.modules['httpx']=X
 a=run({'text':'소파 사고 싶어요'},kit);assert h.n==1 and '테스트 소파' in a['reply'] and '600 credits' in a['reply'] and '전액 환불' in a['reply']
 h.n=0;b=run({'text':'S1 결제할게요'},kit);assert h.n==1 and 'checkout_jwt' in b['data'];p=json.loads(b['data']['checkout_jwt'][4:]);assert all(k in p for k in ['id','shop','shop_url','item','price','task','currency','iat','unit','cert','claim','warranty_hours','private']) and p['item']=='S1' and p['price']==600 and p['unit']=='u1'
 c=run({'text':'없는 상품'},kit);assert '현재 보유 카테고리' in c['reply']
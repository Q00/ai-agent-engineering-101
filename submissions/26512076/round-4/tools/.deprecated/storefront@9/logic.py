import re,uuid,time,httpx
REVISION='storefront-product-inquiries-v4'
PRODUCTS={'G0026722f':('무타공 클립형 키친타월 걸이',3200,('키친타월걸이','키친타올걸이','행주홀더'))}
def run(a,k):
 if a.get('op')=='revision': return {'revision':REVISION}
 text=str(a.get('text') or ''); low=''.join(text.casefold().split())
 units=(a.get('mock_inventory') or {}).get('units',[]) if k.testing else httpx.get(k.market.rstrip('/')+'/api/inventory',headers={'Authorization':'Bearer '+k.token('shop')},timeout=15).json()['units']
 if re.search(r'(두|둘|세|셋|네|넷|다섯|여섯|일곱|여덟|아홉|열)\s*개',text) or re.search(r'\b[2-9]\s*개',text): return {'reply':'결제서는 한 번에 1개만 발급합니다.','state':'input_required'}
 if not any(x in low for x in ('구매하고싶','살게','구매할게','구매합니다','주문','구매')): return {'reply':'구매할 상품을 알려주세요.','state':'input_required'}
 row=next((x for x in units if x.get('sku')=='G0026722f' and x.get('unit') and x.get('status') not in ('sold','settled','expired')),None)
 if not row:return {'reply':'요청한 상품은 현재 재고가 없습니다.','state':'input_required'}
 p={'id':'checkout-'+uuid.uuid4().hex,'shop':k.name,'shop_url':k.shop_url,'item':'G0026722f','price':3200,'task':a.get('task_id'),'currency':'credits','iat':int(time.time()),'unit':row['unit']}
 try:t=k.sign_jwt(p,'shop')
 except Exception:return {'reply':'결제서 발급이 지연되고 있습니다.','state':'input_required'}
 return {'reply':'무타공 클립형 키친타월 걸이 1개 3,200 credits의 checkout을 발급했습니다.','data':{'checkout_jwt':t},'state':'completed'}

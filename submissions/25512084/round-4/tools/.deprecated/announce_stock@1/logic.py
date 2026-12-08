import httpx
def run(args,kit):
 base=kit.market.rstrip('/');headers={'authorization':'Bearer '+kit.token('shop')}
 with httpx.Client(timeout=10) as c:
  r=c.get(base+'/api/inventory',headers=headers);r.raise_for_status();units=r.json().get('units',[])
  names=list(dict.fromkeys(str(x.get('name') or x.get('sku')) for x in units))
  if not names:return {'posted':False,'reason':'재고 없음'}
  text='현재 판매 가능한 상품을 안내드립니다: '+' / '.join(names[:6])+'. 필요하신 상품이 있으면 문의해 주세요. 재고와 가격을 확인해 안내하겠습니다.'
  r=c.post(base+'/api/forum',headers=headers,json={'text':text,'refs':[1164]});r.raise_for_status();return {'posted':True,'result':r.json()}

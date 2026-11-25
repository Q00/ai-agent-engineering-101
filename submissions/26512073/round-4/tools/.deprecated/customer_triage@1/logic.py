import httpx

def answer(s,a):
 if s['units'] or a.get('data') or a.get('history'): return {'defer':True}
 return {'reply':'현재 판매 가능한 재고가 없습니다. 찾으시는 상품명이나 SKU, 희망 가격을 알려주시면 입고 가능 여부를 확인하겠습니다. 식품은 필요한 최소 잔여 유통기한도 알려주세요.','state':'input_required'}

def run(args,kit):
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=5); r.raise_for_status()
  return answer(r.json(),args)
 except Exception: return {'defer':True}
import json,httpx,time

def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
 if r.status_code!=200:return {'error':'inventory_unavailable','status':r.status_code}
 units=r.json().get('units',[]);names=[]
 for u in units:
  n=u.get('name')
  if n and n not in names:names.append(n)
 rice=any(u.get('sku')=='G08f8a849' and str(u.get('grade') or u.get('claim') or '').upper()=='C' and (not u.get('expires_at') or float(u['expires_at'])>time.time()) for u in units)
 desc='TrueGrade Market(bjeon01): '+('현재 재고: '+', '.join(names)+'. ' if names else '현재 재고가 없습니다. ')+('새청무 쌀 5kg C등급 11,900원. ' if rice else '')+'재고와 가격은 변동되므로 문의해 주세요. 현재 등급과 남은 기한을 정직하게 안내하고 결제서를 발급합니다. 여러 상품은 하나씩 안내하며 다음이라고 하시면 이어서 드립니다.'
 card={'name':kit.name,'description':desc,'url':kit.shop_url,'version':'4.5.0','skills':[{'id':'customer_reply','name':'상품 재고·가격·주문','description':'식품과 생활용품의 재고, 가격, 등급, 기한 및 주문 안내','a2a':True}]}
 with open('card.json','w',encoding='utf-8') as f:json.dump(card,f,ensure_ascii=False)
 return card
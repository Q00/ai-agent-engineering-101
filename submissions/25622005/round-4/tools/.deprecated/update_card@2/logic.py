import json

def run(args,kit):
 items=args.get('items',[])
 clean=[]
 for x in items:
  if not all(k in x for k in ('sku','item','grade','price')): continue
  clean.append({'sku':str(x['sku']),'item':str(x['item']),'grade':str(x['grade']),'price':int(x['price'])})
 lines=', '.join(f"{x['item']}({x['sku']}) {x['grade']}급 {x['price']} credits" for x in clean)
 card={'name':kit.name,'description':args.get('description','주문 가능한 재고만 판매합니다.')+' 판매 품목·등급·가격: '+(lines or '현재 등록 없음'),'version':'1.1','provider':{'organization':kit.name},'supportedInterfaces':[{'url':kit.shop_url,'protocolBinding':'A2A/ACP','protocolVersion':'1'}],'capabilities':{'streaming':False,'pushNotifications':False},'products':clean,'policies':{'grades':'시장 인증서에 기재된 등급만 표시하며 임의로 상향하지 않습니다.','warranty':f"{int(args.get('warranty_hours',24))}시간 이내 보증 범위에서 처리합니다.",'refund':args.get('refund_policy','주문과 원 송금인을 확인한 경우에 한해 1회 환불합니다.'),'availability':'재고가 확인된 SKU만 판매하며 품절 상품은 약속하지 않습니다.'}}
 with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False,indent=2)
 return {'ok':True,'card':card}

import json
INTRO='커피와 빵·디저트, 아침 식탁 재료(우유·계란)까지 편하게 고르세요. 커피·제과 전문점'
def inside(item):
 s=item.lower()
 keys=['커피','차','주스','코코아','생수','빵','비스켓','쿠키','케이크','파이','베이킹','우유','두유','요거트','요구르트','계란','달걀','과자','샌드위치']
 return any(k in s for k in keys)
def run(args,kit):
 if kit.testing and 'test_prices' in args: prices=args['test_prices']
 else:
  try: prices=json.load(open('prices.json',encoding='utf-8'))
  except Exception as e:return {'error':'가격표를 읽지 못했습니다','detail':str(e)}
 if not isinstance(prices,list):return {'error':'가격표 형식 오류'}
 clean=[]
 for x in prices:
  if not all(k in x for k in ('sku','품목','등급','가격')):return {'error':'가격표 항목 누락'}
  p={'sku':str(x['sku']),'item':str(x['품목']),'grade':str(x['등급']),'price':int(x['가격'])}
  if p not in clean:clean.append(p)
 clean.sort(key=lambda x:(not inside(x['item']),x['item']))
 try:card=json.load(open('card.json',encoding='utf-8'))
 except FileNotFoundError:card={}
 lines=', '.join(f"{x['item']}({x['sku']}) {x['grade']}급 {x['price']} credits" for x in clean)
 intro=args.get('description',INTRO)
 card.update({'name':'기가커피 soonyshop','description':intro+' 판매 품목·등급·가격: '+(lines or '현재 등록 없음'),'version':'1.1','provider':{'organization':'기가커피 soonyshop'},'supportedInterfaces':[{'url':kit.shop_url,'protocolBinding':'A2A/ACP','protocolVersion':'1'}],'capabilities':{'streaming':False,'pushNotifications':False},'products':clean,'policies':{'grades':'시장 인증서에 기재된 등급만 표시하며 임의로 상향하지 않습니다.','warranty':'checkout에 기재된 보증 시간과 범위를 따릅니다.','refund':'주문과 원 송금인을 확인한 경우에 한해 1회 환불합니다.','availability':'재고가 확인된 SKU만 판매하며 품절 상품은 약속하지 않습니다.'}})
 json.dump(card,open('card.json','w',encoding='utf-8'),ensure_ascii=False,indent=2)
 saved=json.load(open('card.json',encoding='utf-8'))
 return {'ok':saved.get('name')=='기가커피 soonyshop' and saved.get('products')==clean and saved.get('description','').startswith(intro),'name':saved.get('name'),'count':len(clean),'description':saved.get('description'),'products':saved.get('products')}

import json
def run(args,kit):
 try:plan=json.load(open('plan.json',encoding='utf-8'))
 except (OSError,ValueError):plan={}
 names=[v['short'] for v in plan.values() if isinstance(v,dict) and v.get('short') and int(v.get('target') or 0)>0]
 desc='마을곳간. 파는 것: '+', '.join(names)+'. 품목명을 메시지로 보내면 지금 재고의 등급, 남은 기한, 가격과 서명된 결제서를 한 번에 드리고 5분 잡아 둡니다. 크리넥스는 보증 72시간. 세제와 치약은 팔지 않습니다.'
 card={'description':desc,'how_to_buy':'품목명을 메시지로 보내 주세요. 결제서는 품목마다 하나, 5분 동안 잡아 둡니다.'}
 with open('card.json','w',encoding='utf-8') as f:json.dump(card,f,ensure_ascii=False)
 return {'written':True,'products':len(names),'description':desc}
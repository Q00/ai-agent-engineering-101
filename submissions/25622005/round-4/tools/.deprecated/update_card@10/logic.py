import json
INTRO='커피와 빵·디저트, 아침 식탁 재료를 편하게 고르세요.'
SKILLS=['실재고·등급·즉시 결제서 발급','단골 3% 할인','C등급 초특가(보증 없음)']
def short(s):
 s=''.join(str(s).split())
 return s[:12]
def run(args,kit):
 prices=args.get('test_prices') if kit.testing and 'test_prices' in args else json.load(open('prices.json',encoding='utf-8'))
 if not isinstance(prices,list): return {'error':'가격표 형식 오류'}
 rows=[]
 for x in prices:
  if not all(k in x for k in ('품목','등급','가격')): continue
  rows.append({'item':short(x['품목']),'grade':str(x['등급']),'price':int(x['가격'])})
 ab=[x for x in rows if x['grade'] in ('A','B')][:10]
 cs=[x for x in rows if x['grade']=='C'][:8]
 chosen=ab+cs
 try: card=json.load(open('card.json',encoding='utf-8'))
 except Exception: card={}
 card.update({'name':'기가커피 soonyshop','description':args.get('description',INTRO)+' 상품: '+' / '.join(f"{x['item']} {x['grade']}급 {x['price']} credits" for x in chosen),'products':chosen,'skills':SKILLS,'provider':{'organization':'기가커피 soonyshop'},'supportedInterfaces':[{'url':kit.shop_url,'protocolBinding':'A2A/ACP','protocolVersion':'1'}]})
 json.dump(card,open('card.json','w',encoding='utf-8'),ensure_ascii=False,indent=2)
 saved=json.load(open('card.json',encoding='utf-8'))
 return {'ok':saved.get('products')==chosen and saved.get('skills')==SKILLS,'count':len(chosen),'ab':len(ab),'c':len(cs),'products':chosen}

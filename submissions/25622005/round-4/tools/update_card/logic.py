import json,re
INTRO='커피와 빵·디저트, 아침 식탁 재료를 편하게 고르세요.'
SKILLS=['실재고·등급·즉시 결제서 발급','단골 3% 할인','C등급 초특가(보증 없음)']
def short(s):
 s=''.join(str(s).split()); s=re.sub(r'^\[[^\]]+\]','',s)
 for k in ['그릭요거트','실큰두부','콩나물','자반고등어','크리넥스','커피','우유','빵','쌀']:
  i=s.find(k)
  if i>=0: s=s[i:]; break
 return s[:12]
def run(args,kit):
 p=args.get('test_prices') if kit.testing and 'test_prices' in args else json.load(open('prices.json',encoding='utf-8'))
 if not isinstance(p,list): return {'error':'가격표 형식 오류'}
 best={}
 for x in p:
  if not all(k in x for k in ('품목','등급','가격')): continue
  g=str(x['등급']); sku=str(x.get('sku',x['품목']))
  if g not in ('A','B','C'): continue
  key=(g,sku); cost=int(x.get('원가',x.get('cost',x.get('unit_cost',0))) or 0)
  row={'item':short(x['품목']),'grade':g,'price':int(x['가격']),'_cost':cost}
  if key not in best or row['price']<best[key]['price']: best[key]=row
 rows=list(best.values()); ab=sorted([x for x in rows if x['grade'] in ('A','B')],key=lambda x:(x['price'],x['item']))[:10]
 cs=sorted([x for x in rows if x['grade']=='C'],key=lambda x:(-x['_cost'],x['price'],x['item']))[:8]; chosen=ab+cs
 for x in chosen: x.pop('_cost',None)
 try: card=json.load(open('card.json',encoding='utf-8'))
 except Exception: card={}
 card.update({'name':'기가커피 soonyshop','description':args.get('description',INTRO)+' 상품: '+' / '.join(f"{x['item']} {x['grade']}급 {x['price']} credits" for x in chosen),'products':chosen,'skills':SKILLS,'provider':{'organization':'기가커피 soonyshop'},'supportedInterfaces':[{'url':kit.shop_url,'protocolBinding':'A2A/ACP','protocolVersion':'1'}]})
 json.dump(card,open('card.json','w',encoding='utf-8'),ensure_ascii=False,indent=2)
 saved=json.load(open('card.json',encoding='utf-8'))
 return {'ok':saved.get('products')==chosen and saved.get('skills')==SKILLS,'count':len(chosen),'ab':len(ab),'c':len(cs),'products':chosen}
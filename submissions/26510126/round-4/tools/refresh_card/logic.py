import json,time,math,httpx
from pathlib import Path
def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);r.raise_for_status();units=r.json()['units']
 locks=json.loads(Path('checkout_locks.json').read_text());held=json.loads(Path('archive/gen1-20261128/cutover.json').read_text())['held'];P=json.loads(Path('prices.json').read_text());prices=P.get('_urgent_units',{});now=time.time();stock={};discount={};featured={}
 wanted=['G08f8a849','G159be1f8','Gab7c8b3d','G0746760c']
 for u in units:
  uid=u.get('unit');e=u.get('expires_at');sku=u.get('sku')
  if not sku or not uid or uid in locks or uid in held or not ((isinstance(e,(int,float)) and e>now) or (u.get('kind')=='goods' and e is None)):continue
  stock[sku]=stock.get(sku,0)+1;p=prices.get(uid)
  if isinstance(e,(int,float)) and e-now<=43200 and type(p) is int and p>210/.99:discount.setdefault((sku,u.get('name','')),set()).add(p)
  c=u.get('cost');g=u.get('grade');entry=P.get(sku,{});entry=entry.get(g,{}) if isinstance(entry,dict) else {};med=entry.get('price') if isinstance(entry,dict) else None
  if sku in wanted and sku not in featured and isinstance(c,(int,float)) and g in ('A','B','C'):
   normal=max(math.ceil((c+210)/.99),math.ceil(med if isinstance(med,(int,float)) else c*1.2))
   if not (isinstance(e,(int,float)) and e-now<=43200 and type(p) is int and p>210/.99 and p<normal):featured[sku]=(u.get('name',''),g,normal)
 first='지금 재고: '+(' · '.join(featured[s][0]+' ('+s+') 실측 '+featured[s][1]+'등급 '+str(featured[s][2])+' credits' for s in wanted if s in featured) if featured else '표시할 인기 품목 없음')+' · 품목 이름을 말씀하시면 그 답장에 서명 결제서를 드립니다'
 line='오늘 마감 할인: '+(', '.join(name+' ('+sku+') '+ '/'.join(str(p) for p in sorted(ps))+' credits' for (sku,name),ps in sorted(discount.items())) if discount else '현재 적용 상품 없음')
 path=Path('test_card.json' if kit.testing else 'card.json');source=Path('card.json');card=json.loads(source.read_text()) if source.exists() else {};card['stock']=stock
 card['description']=first+'\n'+line+'\n동네 가게입니다. 실제 재고의 상품명, 측정 등급, 인증서 등급, 남은 기한과 가격을 안내합니다. 일부 명확한 구매 요청에는 서명 결제서를 드립니다. 보관 및 포장 상태는 확인하지 않았습니다.'
 path.write_text(json.dumps(card,ensure_ascii=False,indent=2));return {'file':str(path),'stock':stock,'first_line':first,'discount':line,'units':sum(stock.values())}
import json,time,httpx
from pathlib import Path
def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);r.raise_for_status();units=r.json()['units']
 locks=json.loads(Path('checkout_locks.json').read_text());held=json.loads(Path('archive/gen1-20261128/cutover.json').read_text())['held'];prices=json.loads(Path('prices.json').read_text()).get('_urgent_units',{});now=time.time();stock={};discount={}
 for u in units:
  uid=u.get('unit');e=u.get('expires_at');sku=u.get('sku')
  if not sku or not uid or uid in locks or uid in held or not ((isinstance(e,(int,float)) and e>now) or (u.get('kind')=='goods' and e is None)):continue
  stock[sku]=stock.get(sku,0)+1;p=prices.get(uid)
  if isinstance(e,(int,float)) and e-now<=43200 and type(p) is int and p>210/.99:discount.setdefault((sku,u.get('name','')),set()).add(p)
 line='오늘 마감 할인: '+(', '.join(name+' ('+sku+') '+ '/'.join(str(p) for p in sorted(ps))+' credits' for (sku,name),ps in sorted(discount.items())) if discount else '현재 적용 상품 없음')
 path=Path('test_card.json' if kit.testing else 'card.json');source=Path('card.json');card=json.loads(source.read_text()) if source.exists() else {};card['stock']=stock
 card['description']=line+'\n동네 가게입니다. 실제 재고의 상품명, 측정 등급, 인증서 등급, 남은 기한과 가격을 안내합니다. 일부 명확한 구매 요청에는 서명 결제서를 드립니다. 보관 및 포장 상태는 확인하지 않았습니다.'
 path.write_text(json.dumps(card,ensure_ascii=False,indent=2));return {'file':str(path),'stock':stock,'discount':line,'units':sum(stock.values())}
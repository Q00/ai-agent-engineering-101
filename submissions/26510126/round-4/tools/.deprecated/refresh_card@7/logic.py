import httpx,json,collections,time

def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);r.raise_for_status();units=r.json().get('units')
 if not isinstance(units,list):raise ValueError('invalid inventory')
 with open('checkout_locks.json',encoding='utf-8') as f:locks=json.load(f)
 if not isinstance(locks,dict):raise ValueError('invalid locks')
 with open('archive/gen1-20261128/cutover.json',encoding='utf-8') as f:held=json.load(f).get('held',[])
 if not isinstance(held,(list,dict)):raise ValueError('invalid held')
 def valid(u):
  exp=u.get('expires_at');return (isinstance(exp,(int,float)) and exp>time.time()) or (exp is None and u.get('kind')=='goods')
 counts=dict(collections.Counter(u['sku'] for u in units if u.get('sku') and valid(u) and u.get('unit') not in held and u.get('unit') not in locks))
 try:
  with open('card.json',encoding='utf-8') as f:card=json.load(f)
 except FileNotFoundError:card={}
 card['name']=kit.name;card['url']=kit.shop_url.rstrip('/');card['stock']=counts;card['description']='동네 가게입니다. 재고 상품명과 등급, 인증서 등급, 남은 기한과 가격을 확인해 안내합니다. 명확히 확인되는 주문에는 예약 후 서명 결제서를 보내드리며, 확인하지 못한 상태는 별도로 알려드립니다.'
 path='test_card.json' if kit.testing else 'card.json'
 with open(path,'w',encoding='utf-8') as f:json.dump(card,f,ensure_ascii=False)
 return {'stock':counts,'available':sum(counts.values()),'inventory':len(units),'file':path,'url':card['url'],'description':card['description']}

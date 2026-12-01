import json,time,httpx
from pathlib import Path
def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);r.raise_for_status(); units=r.json()['units']; locks=json.loads(Path('checkout_locks.json').read_text()); held=json.loads(Path('archive/gen1-20261128/cutover.json').read_text())['held']; prices=json.loads(Path('prices.json').read_text()).get('_urgent_units',{}); now=time.time(); items=[]
 for u in units:
  p=prices.get(u['unit']);e=u.get('expires_at')
  if u['unit'] not in locks and u['unit'] not in held and isinstance(e,(int,float)) and 0<e-now<=43200 and type(p) is int and p*99>21000:
   c=u.get('cert') or {};c=c.get('cert',c) if isinstance(c,dict) else {};g=c.get('grade') if isinstance(c,dict) else None
   items.append(u['name']+' (단위 '+u['unit']+', 재고 '+str(u.get('grade','미확인'))+'등급, 인증등급 '+str(g or '미기재')+', 약 '+str(round((e-now)/3600,1))+'시간 남음) '+str(p)+' credits')
 card=json.loads(Path('card.json').read_text());old='\n'.join(x for x in card.get('description','').splitlines() if not x.startswith('오늘 마감 할인:'));line='오늘 마감 할인: '+(', '.join(items) if items else '현재 적용 상품 없음');card['description']=line+'\n'+old;path='test_urgent_card.json' if kit.testing else 'card.json';Path(path).write_text(json.dumps(card,ensure_ascii=False));return {'file':path,'first_line':line,'count':len(items)}
import json,time,httpx

def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);r.raise_for_status();u=next((x for x in r.json()['units'] if x.get('unit')=='u-af00b877d491'),None);locks=json.load(open('checkout_locks.json'));held=json.load(open('archive/gen1-20261128/cutover.json'))['held'];prices=json.load(open('prices.json'));now=time.time()
 if not u or u['unit'] in locks or u['unit'] in held or not 0<u['expires_at']-now<5400 or prices.get('_urgent_units',{}).get(u['unit'])!=250:return {'changed':False}
 card=json.load(open('card.json'));c=u.get('cert',{}).get('cert',{}).get('grade');card['description']='동네 가게입니다. 재고와 상태를 확인해 안내하고 명확한 주문에는 서명 결제서를 드립니다. 임박 할인: '+u['name']+' 1개, 재고 '+str(u['grade'])+'등급, 인증서 등급 '+str(c)+', 만료 시각 '+str(int(u['expires_at']))+' (epoch 초), 250 credits. 보관 상태는 확인하지 않았습니다.'
 path='test_urgent_card.json' if kit.testing else 'card.json';open(path,'w').write(json.dumps(card,ensure_ascii=False));return {'changed':True,'file':path,'description':card['description'],'remaining_hours':round((u['expires_at']-now)/3600,2)}

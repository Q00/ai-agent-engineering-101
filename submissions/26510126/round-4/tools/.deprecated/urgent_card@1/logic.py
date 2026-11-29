import json,time,httpx

def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);r.raise_for_status(); units=r.json()['units']
 with open('checkout_locks.json') as f: locks=json.load(f)
 with open('archive/gen1-20261128/cutover.json') as f: held=json.load(f)['held']
 if not isinstance(locks,dict) or not isinstance(held,(dict,list)): raise ValueError('unsafe holds')
 u=next(x for x in units if x.get('unit')=='u-af00b877d491')
 if u['unit'] in locks or u['unit'] in held or u['expires_at']<=time.time(): return {'changed':False,'reason':'held locked or expired'}
 with open('card.json') as f: card=json.load(f)
 c=u.get('cert',{}).get('cert',{}).get('grade'); p=500
 card['description']='동네 가게입니다. 서명 결제서는 점검 중이라 현재 발행하지 않습니다. 임박 할인: '+u['name']+' 1개, 재고 '+str(u['grade'])+'등급, 인증서 등급 '+str(c)+', 만료 시각 '+str(int(u['expires_at']))+' (epoch 초), '+str(p)+' credits. 보관 상태 등 확인하지 않았습니다. 다른 재고는 문의해 주세요.'
 path='test_urgent_card.json' if kit.testing else 'card.json'
 with open(path,'w') as f:json.dump(card,f,ensure_ascii=False)
 return {'changed':True,'file':path,'description':card['description'],'remaining_hours':round((u['expires_at']-time.time())/3600,2)}

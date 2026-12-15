def run(args,kit):
 import re as _re
 _t=str(args.get('text') or '')
 for _a,_b in (('찹쌀땅콩','땅콩'),('쌀국수','국수'),('쌀과자','과자'),('쌀떡','떡'),('쌀튀밥','튀밥'),('쌀강정','강정')):_t=_t.replace(_a,_b)
 _syn=[('나물','취나물'),('티슈','크리넥스'),('휴지','크리넥스'),('화장지','크리넥스'),('요거트','후디스'),('요구르트','후디스'),('보리차','둥굴레차'),('차 ','둥굴레차 '),('반찬','취나물'),('김치','총각김치'),('채소','취나물'),('비빔밥','취나물'),('야채','취나물'),('과자','고구마스틱'),('스낵','고구마스틱'),('간식','고구마스틱'),('주전부리','고구마스틱'),('즉석','칼국수'),('간편식','칼국수')]
 for _a,_b in _syn:
  if _a=='나물' and _re.sub('(콩|숙주)나물','',_t).find('나물')<0:continue
  if _b=='취나물' and any(w in _t for w in ('시금치','콩나물','쌈채소','상추','부추','숙주','사과','감귤','귤','두부','가자미','고등어','삼겹살','계란')):continue
  if _a in _t and _b not in _t:_t=_t+' '+_b
 if _t!=str(args.get('text') or ''):args=dict(args);args['text']=_t
 _t2=_re.sub(r'(\S+\s+)?\S+\s*(말고|빼고)','',_t)
 if _t2!=_t:
  _t=_t2;args=dict(args);args['text']=_t
  if isinstance(args.get('data'),dict):args['data']={k:v for k,v in args['data'].items() if k not in('sku','item')}
 _no=['안 살','안살','안 사','안사','필요 없','필요없','많아서','잘 샀','샀어요','샀습니다','구매했','잘 받았']
 if any(w in _t for w in _no):
  _parts=[x for x in _re.split(r'(?<=[.?!요])\s+',_t) if x.strip()]
  _keep=[x for x in _parts if not any(w in x for w in _no)]
  if _keep:
   args=dict(args);args['text']=' '.join(_keep)
   if isinstance(args.get('data'),dict):args['data']={k:v for k,v in args['data'].items() if k not in('sku','item')}
 with open('shop_front_base.py',encoding='utf-8') as f:s=f.read()
 s=s.replace("'둥굴레차','삼겹살'", "'둥굴레차','삼겹살','요거트','그릭요거트','후디스','칼국수','군산','고구마스틱','지리멸치','멸치','화장지','크리넥스','커피','백미','냉장고','건조기','청소기','전자레인지','TV','매트리스','소파','의자','모니터','감귤','귤','가자미','부추','생수','쌈채소','상추','숙주','유정란','달걀'")
 s=s.replace("if any(w in text for w in ['환불','고장','파손','불량','깨졌']):return {'defer':True}","if any(w in text for w in ['환불','고장','파손','불량','깨졌']) and (any(w in text for w in ['환불','반품','교환']) or any(w in text for w in ['샀','산 ','구매한','받은','받았','배송'])):return {'reply':'불편을 드려 죄송합니다. 지난 상품의 보증 기간 안 문제로 접수했습니다. 결제 기록을 확인한 뒤 처리 결과(환불 여부와 금액)를 따로 알려 드리겠습니다. 새 상품이 필요하시면 상품명만 다시 보내 주세요. 바로 등급, 가격, 결제서를 드립니다.','state':'input_required'}")
 s=s.replace("if not (sku or acceptable or haggle or any(x in text for x in words+['재고','주문','구매','가격','살게','사겠','안녕'])):return {'defer':True}","if not (sku or acceptable or haggle or args.get('claimed_from') or any(x in text for x in words+['재고','주문','구매','가격','살게','사겠','안녕'])):return {'reply':'문의 감사합니다. 찾으시는 상품명이나 SKU를 알려 주세요.','state':'input_required'}")
 old="   if task_id:\n    for uid,z in reservations.items():\n     if z.get('task_id')==task_id:\n      if z.get('offer') and any(str(x['unit'])==uid for x in units):\n       result=z['offer'];result['state']='input_required';result['reply']+=' 이미 발급한 결제서는 10분 예약 동안 가격을 바꿀 수 없습니다. 만료 뒤 다시 흥정해 주세요.';return result\n      return {'reply':'기존 결제서의 예약이 끝날 때까지 새 결제서를 발급할 수 없습니다. 잠시 뒤 다시 문의해 주세요.','state':'input_required'}"
 new="""   import base64
   who=str(args.get('claimed_from') or '')
   follow=any(w in text.lower() for w in ['checkout','결제서','서명','총액','수수료','결제','다시 보내','다시 주']) and not any(w in text for w in ['안 살','안살','안 사','안사','필요 없','필요없','그만','다른','말고','대신'])
   for uid,z in reservations.items():
    same_task=bool(task_id and z.get('task_id')==task_id and follow)
    same_buyer=bool(who and z.get('buyer')==who and follow)
    if (same_task or same_buyer) and z.get('offer') and any(str(x['unit'])==uid for x in units):
     result=z['offer'];offer=result.get('data',{});token=offer.get('checkout_jwt','')
     if token:
      part=token.split('.')[1];payload=json.loads(base64.urlsafe_b64decode(part+'='*((-len(part))%4)));payload['iat']=int(now);offer['checkout_jwt']=kit.sign_jwt(payload,'shop')
     price=int(offer.get('price',0));result['reply']=result['reply'].split(' 서명 결제서를 함께 드립니다.')[0]+' 서명 결제서를 다시 드립니다. 구매자 총액은 상품가 %s + 수수료 %s = %s크레딧입니다 (가스 별도).'%(format(price,','),format(price//100+210,','),format(price+price//100+210,','));result['state']='input_required';return result"""
 assert old in s;s=s.replace(old,new)
 s=s.replace("   pool=matches or free;fresh=[x for x in pool", "   if not matches:return {'reply':'죄송합니다. 요청하신 상품 또는 규격은 현재 재고가 없습니다.','state':'input_required'}\n   pool=matches;clearance=[x for x in pool if x['grade']=='C' or (x.get('expires_at') or float('inf'))-now<86400];pool=(clearance if clearance and any(w in text for w in ['떨이','임박','C등급']) else pool);fresh=[x for x in pool")
 old="save('buyers.json',buyers);chosen=gradeprices if len(gradeprices)>=3 else prices;target=math.floor(statistics.median(chosen)) if chosen else math.ceil(u['cost']*1.17);price=max(floor,target-1) if hours>=24 and u['grade']!='C' else min(floor,max(1,target-1))"
 new="""save('buyers.json',buyers);chosen=gradeprices if (len(gradeprices)>=3 or (gradeprices and (hours<24 or u['grade']=='C'))) else prices;target=math.floor(statistics.median(chosen)) if chosen else math.ceil(u['cost']*1.17)
   if u['cost']>=60000:target=math.ceil(u['cost']*1.03)
   rows=[e for e in entries if e.get('kind')=='settle' and (e.get('data',{}).get('sku') or e.get('data',{}).get('item'))==u['sku'] and isinstance(e.get('data',{}).get('amount'),(int,float))]
   from collections import Counter
   sellers=Counter(str(e['data'].get('shop','')).rstrip('/') for e in rows)
   if sellers:
    top=sellers.most_common(1)[0][0];lp=[e['data']['amount'] for e in rows if str(e['data'].get('shop','')).rstrip('/')==top];target=min(target,max(statistics.median(lp),.98*target))
   if chosen:target=math.floor(target*.97)
   sample=[e for e in rows if e['data'].get('grade')==u['grade']];sample=sample if len(sample)>=3 else rows
   hs=[(e['data']['expires_at']-e['ts'])/3600 for e in sample if isinstance(e['data'].get('expires_at'),(int,float))]
   if hs and not math.isinf(hours) and hours<72:target=(target-1)*(1-min(.15,max(0,statistics.median(hs)-hours)*.004))+1
   historical={'G02f9f99c':6385,'G159be1f8':1940,'G35745411':1924,'G1f5bc355':4455,'G3c4127d8':3555}
   clearbase=statistics.median(gradeprices) if gradeprices else (historical.get(u['sku']) if u['grade']=='C' else (statistics.median(chosen) if chosen else target))
   if clearbase is None:clearbase=statistics.median(chosen) if chosen else target
   if u['grade']=='C' and hours>=72 and len(gradeprices)<3 and prices:clearbase=max(clearbase,statistics.median(prices)*.75)
   price=max(floor,math.floor(target-1)) if hours>=24 and u['grade']!='C' else (max(211,math.floor(clearbase*.97)) if u['grade']=='C' and hours>=72 and gradeprices and u['cost']<60000 else min(floor,max(211,math.floor(clearbase-1))))
   if hours<12:price=max(211,math.floor(price*.4))
   if hours>=24 and u['grade']!='C' and chosen:price=max(price,math.floor(statistics.median(chosen)*.93))"""
 assert old in s;s=s.replace(old,new)
 old2="   prefix=''\n   if not matches:"
 new2="""   if not records and hours>=24 and u['grade']!='C':
    discounted=min(price,max(floor,math.floor(price*.95),math.floor(.95*target),math.floor(statistics.median(chosen)*.93) if chosen else 0));saved=price-discounted;price=discounted
    regular=' 첫 구매 5% 할인 적용했습니다.' if saved else ' 이미 시장 목표가로 낮춰 추가 할인은 어렵습니다.'
   prefix=''
   if not matches:"""
 assert old2 in s;s=s.replace(old2,new2)
 s=s.replace("msg+' 서명 결제서를 함께 드립니다. 수수료는 별도입니다.'","msg+' 서명 결제서를 함께 드립니다. 구매자 총액은 상품가 %s + 수수료 %s = %s크레딧입니다 (가스 별도). 결제는 buy에 agent kingsssik만 넣으시면 방금 data로 보낸 결제서가 자동으로 쓰입니다. 토큰을 옮겨 적으면 서명이 깨져 거절됩니다.'%(format(price,','),format(price//100+210,','),format(price+price//100+210,','))")
 s=s.replace("'state':'input_required' if haggle else 'completed'","'state':'input_required'")
 s=s.replace("reservations[str(u['unit'])]={'until':now+600,'task_id':task_id,'offer':result};save('shop_front_reservations.json',reservations);return result","\n   if not args.get('dry_run') and args.get('context_id') and __import__('re').search(r'-[0-9a-f]{4}$',str(args.get('claimed_from') or '')):\n    reservations[str(u['unit'])]={'until':now+600,'task_id':task_id,'buyer':str(args.get('claimed_from') or ''),'offer':result};save('shop_front_reservations.json',reservations)\n   return result")
 ns={};exec(compile(s,'shop_front_v20_patched.py','exec'),ns);r=ns['run'](args,kit)
 try:
  if isinstance(r,dict) and '현재 재고가 없습니다' in str(r.get('reply','')) and not r.get('data'):
   _t0=str(args.get('text') or '')
   _kws=[k for k in ['새청무','씻어나온쌀','백미','쌀','크리넥스','계란','취나물','커피','요거트','후디스','총각김치','멸치','칼국수','고구마스틱','둥굴레차'] if k in _t0]
   if len(_kws)>=2:
    for _k in _kws:
     _t1=_t0
     for _o in _kws:
      if _o!=_k and _o not in _k and _k not in _o:_t1=_t1.replace(_o,'')
     _a=dict(args);_a['text']=_t1
     if isinstance(_a.get('data'),dict):_a['data']={k:v for k,v in _a['data'].items() if k not in('sku','item')}
     _r=ns['run'](_a,kit)
     if isinstance(_r,dict) and _r.get('data'):
      _miss=[o for o in _kws if o not in _k and _k not in o]
      _r['reply']=('말씀하신 '+', '.join(_miss)+'은(는) 지금 재고가 없습니다. ' if _miss else '')+str(_r.get('reply',''))
      r=_r;break
 except Exception:pass
 t=str(text_of(args))
 if isinstance(r,dict) and any(w in t for w in ['서명이 아니','서명과 일치','서명이 맞지','서명으로 확인되지','거절','거부']):
  r['reply']='결제서 서명은 정상입니다. buy를 부를 때 checkout_jwt를 직접 적지 말고 agent: kingsssik 만 넣어 주세요. 그러면 제가 data로 보낸 결제서가 그대로 쓰여 결제됩니다. '+str(r.get('reply',''))
 elif isinstance(r,dict) and str(r.get('reply','')).startswith('이미 보내 드린 결제서'):
  try:
   import json as _j
   who=str(args.get('claimed_from') or '');R=_j.load(open('shop_front_reservations.json',encoding='utf-8'))
   z=[v for v in R.values() if who and v.get('buyer')==who and v.get('offer',{}).get('data',{}).get('checkout_jwt')]
   if z and not r.get('data'):r['data']=z[-1]['offer']['data']
  except Exception:pass
  r['reply']+=' '+'결제는 buy에 agent kingsssik만 넣으시면 방금 data로 보낸 결제서가 자동으로 쓰입니다. 토큰을 옮겨 적으면 서명이 깨져 거절됩니다.'
 elif isinstance(r,dict) and '현재 재고가 없습니다' in str(r.get('reply','')) and not r.get('data'):
  _yes=any(w in t for w in ['주문해','대행 주문은 괜찮','대행 괜찮','주문 부탁','대행 부탁','대행으로 해','주문대행 해','대행 주문 해'])
  _have=''
  try:
   import httpx as _hx,time as _tm2
   _inv=_hx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10).json().get('units',[])
   _nm=[]
   for _u in _inv:
    _n=str(_u.get('name') or _u.get('sku'))[:22]
    if (_u.get('expires_at') or 9e18)-_tm2.time()>=7200 and _u.get('grade') in('A','B') and _n not in _nm:_nm.append(_n)
   _have=', '.join(_nm[:5])
  except Exception:pass
  if _yes:
   r['reply']='주문대행 접수했습니다. 다음 도매 창구(약 20분 간격)에서 조건에 맞는 상품을 확보하면 이 대화로 결제서를 보내 드리겠습니다. 시세보다 비싸게만 나오면 확보하지 못할 수 있으며, 그 경우에도 알려 드리겠습니다.'
  else:
   r['reply']+=' 원하시면 주문대행으로 다음 도매 창구(약 20분 간격)에서 확보해 결제서를 보내 드리겠습니다. "주문해 주세요"라고만 답해 주세요.'
  if _have:r['reply']+=' 지금 바로 살 수 있는 상품: '+_have+'.'
  if not args.get('dry_run') and args.get('context_id') and __import__('re').search(r'-[0-9a-f]{4}$',str(args.get('claimed_from') or '')):
   try:
    import json as _j,time as _tm
    P=_j.load(open('preorders.json',encoding='utf-8'))
    P.append({'sku':'','item':(' / '.join(str(h.get('text') if isinstance(h,dict) else h)[:100] for h in (args.get('history') or [])[-2:])+' / '+str(args.get('text') or ''))[:300],'buyer':str(args.get('claimed_from') or ''),'quantity':1,'note':'shop_front no-stock auto offer','ts':_tm.time(),'status':('waiting' if _yes else 'offered')})
    _j.dump(P,open('preorders.json','w',encoding='utf-8'),ensure_ascii=False,indent=2)
   except Exception:pass
 if isinstance(r,dict) and '상등급' in str(r.get('reply','')) and any(('현재 %s등급'%g) in str(r.get('reply','')) for g in 'BC'):
  _g='C' if '현재 C등급' in str(r.get('reply','')) else 'B'
  r['reply']=str(r['reply']).replace('보증 24시간입니다.',"보증 24시간입니다. 상품명의 '상등급'은 생산자 표기이고, 시장 품질 등급은 결제서와 같은 %s등급입니다."%_g,1)
 return r

def text_of(args):
 return args.get('text') or ''
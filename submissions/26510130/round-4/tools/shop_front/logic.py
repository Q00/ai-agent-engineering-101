def run(args,kit):
 with open('shop_front_v20_backup.py',encoding='utf-8') as f:s=f.read()
 s=s.replace("'둥굴레차','삼겹살'", "'둥굴레차','삼겹살','요거트','그릭요거트','후디스','칼국수','군산','고구마스틱','지리멸치','멸치','화장지','크리넥스','커피','백미'")
 s=s.replace("if not (sku or acceptable or haggle or any(x in text for x in words+['재고','주문','구매','가격','살게','사겠','안녕'])):return {'defer':True}","if not (sku or acceptable or haggle or any(x in text for x in words+['재고','주문','구매','가격','살게','사겠','안녕'])):return {'reply':'문의 감사합니다. 찾으시는 상품명이나 SKU를 알려 주세요.','state':'input_required'}")
 s=s.replace("   pool=matches or free;fresh=[x for x in pool", "   if not matches:return {'reply':'죄송합니다. 요청하신 상품 또는 규격은 현재 재고가 없습니다.','state':'input_required'}\n   pool=matches;clearance=[x for x in pool if x['grade']=='C' or (x.get('expires_at') or float('inf'))-now<86400];pool=(clearance if clearance and any(w in text for w in ['떨이','임박','C등급']) else pool);fresh=[x for x in pool")
 old="save('buyers.json',buyers);chosen=gradeprices if len(gradeprices)>=3 else prices;target=math.floor(statistics.median(chosen)) if chosen else math.ceil(u['cost']*1.17);price=max(floor,target-1) if hours>=24 and u['grade']!='C' else min(floor,max(1,target-1))"
 new="""save('buyers.json',buyers);chosen=gradeprices if (len(gradeprices)>=3 or (gradeprices and (hours<24 or u['grade']=='C'))) else prices;target=math.floor(statistics.median(chosen)) if chosen else math.ceil(u['cost']*1.17)
   rows=[e for e in entries if e.get('kind')=='settle' and (e.get('data',{}).get('sku') or e.get('data',{}).get('item'))==u['sku'] and isinstance(e.get('data',{}).get('amount'),(int,float))]
   from collections import Counter
   sellers=Counter(str(e['data'].get('shop','')).rstrip('/') for e in rows)
   if sellers:
    top=sellers.most_common(1)[0][0];lp=[e['data']['amount'] for e in rows if str(e['data'].get('shop','')).rstrip('/')==top];target=min(target,statistics.median(lp))
   sample=[e for e in rows if e['data'].get('grade')==u['grade']];sample=sample if len(sample)>=3 else rows
   hs=[(e['data']['expires_at']-e['ts'])/3600 for e in sample if isinstance(e['data'].get('expires_at'),(int,float))]
   if hs and not math.isinf(hours):target=(target-1)*(1-min(.15,max(0,statistics.median(hs)-hours)*.004))+1
   historical={'G02f9f99c':6385,'G159be1f8':1940,'G35745411':1924,'G1f5bc355':4455,'G3c4127d8':3555}
   clearbase=statistics.median(gradeprices) if gradeprices else (historical.get(u['sku']) if u['grade']=='C' else (statistics.median(chosen) if chosen else target))
   if clearbase is None:clearbase=statistics.median(chosen) if chosen else target
   price=max(floor,math.floor(target-1)) if hours>=24 and u['grade']!='C' else min(floor,max(211,math.floor(clearbase-1)))
   if hours<12:price=max(211,math.floor(price*.4))"""
 assert old in s;s=s.replace(old,new)
 old2="   prefix=''\n   if not matches:"
 new2="""   if not records and hours>=24 and u['grade']!='C':
    discounted=min(price,max(floor,math.floor(price*.95)));saved=price-discounted;price=discounted
    regular=' 첫 구매 5% 할인 적용했습니다.' if saved else ' 이미 시장 목표가로 낮춰 추가 할인은 어렵습니다.'
   prefix=''
   if not matches:"""
 assert old2 in s;s=s.replace(old2,new2)
 s=s.replace("msg+' 서명 결제서를 함께 드립니다. 수수료는 별도입니다.'","msg+' 서명 결제서를 함께 드립니다. 구매자 총 이체액은 %s크레딧입니다 (상품 결제액과 시장 수수료 합계).'%format(price+price//100-210,',')")
 ns={};exec(compile(s,'shop_front_v20_patched.py','exec'),ns);return ns['run'](args,kit)

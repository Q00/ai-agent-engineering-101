import httpx,json,time,hashlib,os,fcntl,re

def merge_known_shop_urls(current,url):
 rows=current if isinstance(current,list) else []
 safe=[x for x in rows if isinstance(x,str) and x.startswith('https://')]
 if isinstance(url,str) and url.startswith('https://') and url not in safe:safe.append(url)
 return safe[-20:]

def restock_timing(restock,now=None):
 """Precompute a sleep that cannot cross the next supply window."""
 now=int(time.time() if now is None else now)
 body=restock if isinstance(restock,dict) else {}
 opens_at=body.get('opens_at');closes_at=body.get('closes_at')
 try:opens_at=int(opens_at)
 except (TypeError,ValueError):opens_at=None
 try:closes_at=int(closes_at)
 except (TypeError,ValueError):closes_at=None
 is_open=bool(body.get('open')) or (opens_at is not None and closes_at is not None and opens_at<=now<closes_at)
 opens_in=max(0,opens_at-now) if opens_at is not None else None
 if is_open:safe=0
 elif opens_in is None:safe=30
 elif opens_in<=20:safe=15
 # Forum publishing is performed by the deterministic control thread.  The
 # conversational worker must stay responsive to arriving households rather
 # than sleeping for several minutes until the next Forum slot.
 else:safe=max(15,min(20,opens_in-20))
 if is_open:
  next_action='supply_now';instruction='do not post or sleep; process supply candidates now'
 elif opens_in is not None and opens_in<=180:
  next_action='preserve_for_supply';instruction='preserve the forum slot; sleep exactly safe_sleep_seconds'
 else:
  next_action='customer_watch';instruction='the control thread handles Forum publishing; do not call announce_stock; sleep at most safe_sleep_seconds and check for customers again'
 return {'server_epoch':now,'open':is_open,'opens_at':opens_at,'closes_at':closes_at,
         'opens_in_seconds':opens_in,'safe_sleep_seconds':safe,
         'next_action':next_action,'instruction':instruction}

def forum_retry_timing(timing,notices,now=None):
 """Keep the conversational worker independent of Forum rate limits.

 The control thread owns deterministic Forum publication.  Coupling the mind
 loop to the 300-second posting interval caused measured multi-minute periods
 in which new household messages could not be handled promptly.
 """
 out=dict(timing) if isinstance(timing,dict) else {}
 return out

DURABLE_SALE_LIMIT=5

def durable_priority(timing,inventory,board,window,fridge_sales=0):
 """Make the high-value probe explicit in the freshest observation."""
 out=dict(timing) if isinstance(timing,dict) else {}
 owned=set(inventory.get('owned_skus',[])) if isinstance(inventory,dict) else set()
 rank=board.get('own_rank') if isinstance(board,dict) else None
 same_window=isinstance(window,dict) and window.get('opens_at')==out.get('opens_at')
 committed=same_window and isinstance(window.get('committed_sku'),str)
 if out.get('open') is True and isinstance(rank,int) and rank>1 and 'G4e4eabdb' not in owned and not committed and int(fridge_sales)<DURABLE_SALE_LIMIT:
  out['next_action']='durable_probe'
  out['instruction']='call supply_pay with mode=durable_probe now, before ledger_intel or any general supply; never call a separate durable_probe tool'
 return out

def verified_sealed_sale(public_entry,private_body):
 """Return our revealed sale only when it matches the public commitment."""
 if isinstance(private_body,list):
  for candidate in private_body:
   sale=verified_sealed_sale(public_entry,candidate)
   if sale:return sale
  return None
 if not isinstance(public_entry,dict) or not isinstance(private_body,dict):return None
 public=public_entry.get('data') or {};expected=public.get('sealed')
 if not isinstance(expected,str):return None
 dicts=[]
 def collect(v):
  if not isinstance(v,dict):return
  dicts.append(v)
  for child in v.values():
   if isinstance(child,dict):collect(child)
 collect(private_body)
 salts=[v.get('salt') for v in dicts if isinstance(v.get('salt'),str)]
 helds=[]
 for v in dicts:
  for key in ('data','held','sale','payload','private','revealed','reveal'):
   if isinstance(v.get(key),dict):helds.append(v[key])
  flat={k:w for k,w in v.items() if k not in ('seq','order','salt','sealed')}
  if any(k in flat for k in ('sku','item')):helds.append(flat)
 held=None
 for salt in salts:
  for candidate in helds:
   raw=salt+json.dumps(candidate,sort_keys=True,separators=(',',':'),ensure_ascii=False)
   if hashlib.sha256(raw.encode()).hexdigest()==expected:held=candidate;break
  if held is not None:break
 if held is None:return None
 sku=held.get('sku') or held.get('item');price=held.get('amount') or held.get('price')
 grade=held.get('grade') or held.get('claim')
 if not isinstance(sku,str) or type(price)!=int or price<=0 or grade not in ('A','B','C'):return None
 sale={'sku':sku,'grade':grade,'price':price,'settled_at':public_entry.get('ts'),
       'ledger_seq':public_entry.get('seq'),'settled':True}
 # Keep only the minimum verified fields needed to honour a Round 4 warranty.
 # They are accepted only after the held body matches the public commitment.
 order=public.get('order');buyer=held.get('buyer') or held.get('customer')
 tx_hash=held.get('tx_hash');warranty=held.get('warranty_hours');unit=held.get('unit')
 if isinstance(order,str):sale['order']=order
 if isinstance(buyer,str):sale['buyer']=buyer
 if isinstance(tx_hash,str) and __import__('re').fullmatch(r'0x[0-9a-fA-F]{64}',tx_hash):sale['tx_hash']=tx_hash
 if isinstance(warranty,(int,float)) and 0<=float(warranty)<=72:sale['warranty_hours']=float(warranty)
 if isinstance(unit,str):sale['unit']=unit
 return sale

def verified_public_sale(public_entry):
 """Normalize an ordinary public settlement without trusting free-form text."""
 if not isinstance(public_entry,dict) or public_entry.get('kind')!='settle':return None
 public=public_entry.get('data')
 if not isinstance(public,dict) or isinstance(public.get('sealed'),str):return None
 sku=public.get('sku') or public.get('item');price=public.get('amount') or public.get('price')
 grade=public.get('grade');seq=public_entry.get('seq');settled_at=public_entry.get('ts')
 if not isinstance(sku,str) or not re.fullmatch(r'G[0-9a-fA-F]{8}',sku):return None
 if type(price)!=int or price<=0 or type(seq)!=int or not isinstance(settled_at,(int,float)):return None
 if grade not in ('A','B','C'):return None
 sale={'sku':sku,'grade':grade,'price':price,'settled_at':settled_at,
       'ledger_seq':seq,'settled':True}
 for key in ('order','buyer','unit'):
  if isinstance(public.get(key),str):sale[key]=public[key]
 tx_hash=public.get('tx_hash');warranty=public.get('warranty_hours')
 if isinstance(tx_hash,str) and re.fullmatch(r'0x[0-9a-fA-F]{64}',tx_hash):sale['tx_hash']=tx_hash
 if isinstance(warranty,(int,float)) and 0<=float(warranty)<=72:sale['warranty_hours']=float(warranty)
 return sale

def merge_proven_sales(current,new_sales):
 base=current if isinstance(current,dict) else {'schema':1,'entries':[]}
 entries=base.get('entries') if isinstance(base.get('entries'),list) else []
 known={e.get('ledger_seq') for e in entries if isinstance(e,dict)}
 prior_qty={}
 for e in entries:
  if isinstance(e,dict) and isinstance(e.get('sku'),str):prior_qty[e['sku']]=max(prior_qty.get(e['sku'],1),int(e.get('target_qty',1)))
 added=[]
 for sale in new_sales if isinstance(new_sales,list) else []:
  if not isinstance(sale,dict) or sale.get('ledger_seq') in known:continue
  row=dict(sale);row['target_qty']=prior_qty.get(row.get('sku'),1);entries.append(row);known.add(row.get('ledger_seq'));added.append(row)
 base['schema']=1;base['entries']=entries
 return base,added

def certificate_brief(unit):
 env=unit.get('cert') if isinstance(unit,dict) else None
 cert=env.get('cert') if isinstance(env,dict) else None
 grade=cert.get('grade') if isinstance(cert,dict) else None
 present=isinstance(env,dict) and isinstance(env.get('sig'),str) and isinstance(cert,dict)
 return grade,present

def certificate_schema(unit):
 """Return field names and nesting only; never certificate values/signatures."""
 env=unit.get('cert') if isinstance(unit,dict) else None
 cert=env.get('cert') if isinstance(env,dict) else None
 nested={}
 if isinstance(cert,dict):
  for key,value in cert.items():
   if isinstance(value,dict):nested[str(key)]=sorted(str(k) for k in value.keys())
 return {'envelope_keys':sorted(str(k) for k in env.keys()) if isinstance(env,dict) else [],
         'certificate_keys':sorted(str(k) for k in cert.keys()) if isinstance(cert,dict) else [],
         'nested_keys':nested}

def card_name(name,sku):
 text=' '.join(str(name or sku).split())
 text=__import__('re').sub(r'\[[^]]+\]','',text).strip()
 # The catalogue's formal tissue name omits the ordinary noun households use
 # and the generic truncation hid its 24-roll pack size.  Keep the factual
 # brand/count while making the exact current "휴지 24롤" demand searchable.
 if any(term in text for term in ('크리넥스','화장지','티슈')):
  rolls=__import__('re').search(r'(\d+)\s*롤',text)
  return f'크리넥스 휴지{rolls.group(1)}롤' if rolls else '크리넥스 휴지'
 # Milk pack count is a purchase constraint, not expendable display text.
 # Showing only "우유200mL" made a household visit for a small carton even
 # though the actual sale unit was 24 cartons, then leave without a deal.
 if '우유' in text and '두유' not in text:
  size=__import__('re').search(r'(\d+(?:\.\d+)?)\s*(ml|l)(?=$|[^A-Za-z])',text,__import__('re').I)
  pack=__import__('re').search(r'(\d+)\s*(?:팩|개입|개)',text,__import__('re').I)
  amount=size.group(1)+size.group(2) if size else ''
  count=f'×{pack.group(1)}팩' if pack else ''
  return f'우유{amount}{count}' if amount or count else '우유'
 # Keep package identity intact on the scarce public-card surface.  The
 # generic 14-character fallback cut live catalogue names into misleading
 # fragments such as ``칼국수 3인세`` and ``혼합22곡 4kg (2kg``.  Household
 # routing then cannot safely repeat the product it saw.  These are ordinary
 # searchable catalogue families, not aliases for absent inventory.
 if '칼국수' in text:
  portions=__import__('re').search(r'(\d+)\s*인분',text)
  if portions:return f'칼국수{portions.group(1)}인분'
  set_size=__import__('re').search(r'(\d+)\s*인\s*세트',text)
  return f'칼국수 {set_size.group(1)}인세트' if set_size else '칼국수'
 if '혼합22곡' in text:
  weight=__import__('re').search(r'\d+(?:\.\d+)?\s*kg',text,__import__('re').I)
  return '혼합22곡'+(weight.group(0).replace(' ','') if weight else '')
 labels=('양념치킨','치킨','계란','취나물','감귤','사과','고등어','늘보리','쌀','둥굴레차','삼겹살','돼지갈비','총각김치','연두부','두부','그릭요거트','시금치','쌈채소','생수','두유','우유','콩나물','가자미','김치','크래커','고구마스틱','과자','스파게티','커피','식빵','현미','백미','부추')
 label=next((x for x in labels if x in text),None)
 m=__import__('re').search(r'\d+(?:\.\d+)?\s*(?:kg|g|ml|l|구|팩)',text,__import__('re').I)
 return (label+(m.group(0).replace(' ','') if m else '')) if label else text[:14].rstrip()

def thought_package_compatible(unit,thought):
 """Reject a need signal when its pack constraint excludes this live unit."""
 name=str(unit.get('name','')) if isinstance(unit,dict) else ''
 value=str(thought or '')
 if '우유' in name and '두유' not in name:
  pack=__import__('re').search(r'(\d+)\s*(?:팩|개입|개)',name,__import__('re').I)
  count=int(pack.group(1)) if pack else 1
  asks_small=bool(__import__('re').search(r'소포장|낱개|더\s*작은|작은\s*포장|(?:한|1)\s*(?:팩|개)',value))
  explicitly_accepts=bool(__import__('re').search(rf'(?<!\d){count}\s*(?:팩|개입|개)',value))
  if count>=12 and asks_small and not explicitly_accepts:return False
 return True

def active_need_count(unit,thoughts):
 category=str(unit.get('category',''));leaf=category.rsplit('>',1)[-1]
 # A parent taxonomy can combine siblings (for example
 # "계란/유제품>요거트").  Match the product name and leaf category only,
 # otherwise every egg need is falsely counted as yogurt demand.
 text=(str(unit.get('name',''))+' '+('' if '/' in leaf else leaf)).lower()
 mapping=(
  (('현미','잡곡'),('현미','잡곡','보리쌀')),
  (('쌀','백미'),('쌀','백미')),
  (('계란','유정란'),('계란','달걀')),
  (('두부','연두부'),('두부','연두부','순두부')),
  (('부추','시금치','취나물','쌈채소','채소'),('채소','나물','부추','시금치','취나물','쌈채소')),
  (('가자미','고등어','생선','해산물'),('생선','가자미','고등어','해산물')),
  (('김치',),('김치',)),
  # These products share a catalogue parent, but households do not treat
  # them as interchangeable.  Counting milk/soy-milk thoughts as yogurt
  # demand made one C-grade yogurt crowd out the exact egg, rice and
  # vegetable items households were currently seeking.
  (('요거트',),('요거트',)),
  (('우유',),('우유',)),
  (('두유',),('두유',)),
  (('삼겹살','돼지고기','고기'),('고기','삼겹살','돼지고기')),
  # A bare "물" also appears in 음식물, 세탁물 and many unrelated thoughts.
  # Count only explicit drinking-water intent so bottled water cannot crowd
  # out tofu or vegetables on the public card.
  (('생수',),('생수','마실 물','먹는 물')),
  (('커피',),('커피',)),
  (('둥굴레차','녹차','허브차'),('둥굴레차','녹차','허브차','차가 다 떨어','차도 떨어')),
  (('티슈','크리넥스','화장지'),('티슈','휴지','화장지')),
  # Bleach/percarbonate is a broad laundry supply, not detergent or fabric
  # softener. Count only wording that can honestly accept this exact product.
  (('표백제','과탄산소다'),('세탁용품','표백제','과탄산소다')),
  (('냉장고','냉동고'),('냉장고','냉동고')),
 )
 needs=[]
 for item_terms,need_terms in mapping:
  if any(x in text for x in item_terms):needs.extend(need_terms)
 if not needs:return 0
 negative=r'(?:필요\s*없|살\s*필요\s*없|사지\s*않|안\s*(?:사|살)|이미\s*(?:있|샀)|있으니\s*살\s*필요\s*없)'
 durable_fridge=any(x in text for x in ('냉장고','냉동고'))
 def positive(thought):
  if not thought_package_compatible(unit,thought):return False
  clauses=[x for x in __import__('re').split(r'[,.!?\n]+|지만|는데',str(thought)) if x]
  if durable_fridge:
   # "냉장고에 반찬이 비었다" is demand for food, not an appliance.
   # Require explicit failure/replacement/purchase intent exactly as the
   # Forum discovery path does, so the expensive durable cannot displace a
   # proven staple on the public card through a storage-context false hit.
   fridge_need=r'(?:냉장고|냉동고).{0,12}(?:고장|교체|바꿔|필요|사야|구매)|(?:고장|교체|바꿔|필요).{0,12}(?:냉장고|냉동고)'
   return any(__import__('re').search(fridge_need,clause) and
              not __import__('re').search(negative,clause) for clause in clauses)
  return any(any(term in clause for term in needs) and not __import__('re').search(negative,clause) for clause in clauses)
 return sum(1 for thought in thoughts if positive(thought))

def exact_need_count(unit,thoughts):
 """Count product-specific household wording, excluding broad categories.

 A thought such as "채소가 필요하다" is useful category evidence, but it
 must not promote every held vegetable ahead of products that are actually
 settling now.  Exact product words remain stronger than market aggregates.
 """
 category=str(unit.get('category',''));leaf=category.rsplit('>',1)[-1]
 text=(str(unit.get('name',''))+' '+('' if '/' in leaf else leaf)).lower()
 groups=(
  (('현미','잡곡'),('현미','잡곡','보리쌀')),
  (('쌀','백미'),('쌀','백미')),
  (('계란','유정란'),('계란','달걀','유정란')),
  (('두부','연두부','순두부'),('두부','연두부','순두부')),
  (('부추',),('부추',)),(('시금치',),('시금치',)),
  (('취나물',),('취나물',)),(('쌈채소',),('쌈채소',)),
  (('가자미',),('가자미',)),(('고등어',),('고등어',)),
  (('김치',),('김치',)),(('요거트',),('요거트',)),
  (('우유',),('우유',)),(('두유',),('두유',)),
  (('삼겹살',),('삼겹살',)),(('생수',),('생수',)),
  (('커피',),('커피',)),(('둥굴레차',),('둥굴레차',)),
  (('티슈','크리넥스','화장지'),('티슈','크리넥스','화장지','휴지')),
  (('냉장고','냉동고'),('냉장고','냉동고')),
 )
 terms=[]
 for item_terms,need_terms in groups:
  if any(term in text for term in item_terms):terms.extend(need_terms)
 if not terms:return 0
 negative=r'(?:필요\s*없|살\s*필요\s*없|사지\s*않|안\s*(?:사|살)|이미\s*(?:있|샀)|있으니\s*살\s*필요\s*없)'
 durable_fridge=any(x in text for x in ('냉장고','냉동고'))
 def positive(thought):
  if not thought_package_compatible(unit,thought):return False
  clauses=[x for x in __import__('re').split(r'[,.!?\n]+|지만|는데',str(thought)) if x]
  if durable_fridge:
   fridge_need=r'(?:냉장고|냉동고).{0,12}(?:고장|교체|바꿔|필요|사야|구매)|(?:고장|교체|바꿔|필요).{0,12}(?:냉장고|냉동고)'
   return any(__import__('re').search(fridge_need,clause) and
              not __import__('re').search(negative,clause) for clause in clauses)
  return any(any(term in clause for term in terms) and not __import__('re').search(negative,clause) for clause in clauses)
 return sum(1 for thought in thoughts if positive(thought))

def aligned_sale_prices(units,prices,ledger,now=None):
 """Align the currently preferred grade to a proven price without a loss."""
 out=dict(prices) if isinstance(prices,dict) else {}
 hot=ledger.get('hot_products',[]) if isinstance(ledger,dict) else []
 if isinstance(hot,dict):hot=[dict(v,sku=k) for k,v in hot.items() if isinstance(v,dict)]
 products={p.get('sku'):p for p in hot if isinstance(p,dict) and isinstance(p.get('sku'),str)}
 # The first tea placement drew a buyer who declined at 2,108 credits
 # including fees. Test one lower shared listing after that trial's window.
 now=time.time() if now is None else now
 tea_sku='G0746760c'
 tea_units=[u for u in units if isinstance(u,dict) and u.get('sku')==tea_sku] if isinstance(units,list) else []
 tea_unit=tea_units[0] if len(tea_units)==1 else {}
 tea_expiry=tea_unit.get('expires_at')
 tea_cost=tea_unit.get('cost')
 tea_trial=(1796151060<=now<1796152860  # Dec 2, 03:51–04:21 KST
            and tea_unit.get('unit')=='u-9b6f63140fe4' and tea_unit.get('grade')=='C'
            and type(tea_expiry) in (int,float) and tea_expiry>=now+43200
            and type(tea_cost) in (int,float) and 0<tea_cost<=1680-16-210
            and out.get(tea_sku) in (1880,1680))
 if tea_trial:
  out[tea_sku]=1680
 elif out.get(tea_sku)==1680:
  out[tea_sku]=1880
 # Dec 2, 13:15–13:45 KST: move the held A lot toward the observed
 # 3,070 same-grade sale while still covering its cost after seller fees.
 trial_price=3120
 tea_price_trial=(
  1796184900<=now<1796186700
  and tea_unit.get('unit')=='u-befd601525cb' and tea_unit.get('grade')=='A'
  and type(tea_expiry) in (int,float) and tea_expiry>now+43200
  and type(tea_cost) in (int,float) and 0<tea_cost<=trial_price-trial_price//100-210
  and out.get(tea_sku) in (3300,trial_price)
 )
 if tea_price_trial:
  out[tea_sku]=trial_price
 elif out.get(tea_sku)==trial_price:
  out[tea_sku]=3300
 # One attributable household declined this exact B-grade 500 g citrus lot at
 # 4,809 because the buyer total exceeded 5,000.  The same-grade public p25 is
 # 4,074 and the bounded 727-credit recovery loss is smaller than expiry loss.
 # Bind the experiment to this already-owned unit; replacements never inherit
 # the concession.
 orange_sku='G51044bd3'
 orange=[u for u in units if isinstance(u,dict) and u.get('unit')=='u-ef0ae54253f3' and
         u.get('sku')==orange_sku and u.get('grade')=='B' and u.get('cost')==4551]
 if len(orange)==1 and out.get(orange_sku) in (4809,4074):out[orange_sku]=4074
 rank={'A':3,'B':2,'C':1};best={}
 for u in units if isinstance(units,list) else []:
  if not isinstance(u,dict) or u.get('grade') not in rank or not isinstance(u.get('sku'),str):continue
  exp=u.get('expires_at');key=(rank[u['grade']],float(exp) if isinstance(exp,(int,float)) else float('inf'))
  if u['sku'] not in best or key>best[u['sku']][0]:best[u['sku']]=(key,u)
 for sku,(_,u) in best.items():
  if (tea_trial or tea_price_trial) and sku==tea_sku:continue
  # Recover the accidentally corrupted listing of the one held refrigerator.
  # 198,000 could never pass serve's bounded 41k capital-loss gate against
  # its 372,215 cost, so it advertised a checkout that the shop had to refuse.
  # The measured 349,900 recovery offer nets 346,191: a bounded 26,024 loss,
  # stays below competing B listings, and is scoped to this exact held unit.
  if (sku=='G4e4eabdb' and u.get('unit')=='u-2cb2720ef732' and
      u.get('grade')=='B' and u.get('cost')==372215 and
      type(out.get(sku))==int and out[sku]<349900):
   out[sku]=349900
  # Terminal clearance for the same exact durable after it degraded to C.
  # The top-four benchmark advertises this exact C model at 98,490 while our
  # refrigerator now adds roughly 50k of storage to every staple quote. A
  # truthful 97,900 offer stops that recurring blocker if it converts.
  if (sku=='G4e4eabdb' and u.get('unit')=='u-2cb2720ef732' and
      u.get('grade')=='C' and u.get('cost')==372215):
   out[sku]=97900
  # One held C-grade tissue has a public same-grade settlement at 7,299 and
  # four current households mention tissue.  Unlike C food it cannot spoil;
  # expose this exact unit as a truthful one-off clearance and recover cash.
  if (sku=='Ge7c7a1f6' and u.get('unit')=='u-2183e1fafe71' and
      u.get('grade')=='C' and u.get('kind')=='goods' and u.get('cost')==8935):
   out[sku]=7299
   # This exact terminal liquidation is intentionally below landed cost.
   # Do not let the generic same-grade p25 alignment later in this pass raise
   # it back to 11,400 before a household can act on the advertised offer.
   continue
  # A live lettuce lot crossed from B to C within minutes, but retained its
  # higher acquisition listing.  The public digest therefore raised the
  # price from 4,827 to 5,444 exactly when quality fell.  For a C-grade food
  # lot with at most 24 hours left, cap the shared listing at the smallest
  # price that still clears landed cost plus one credit after the 1% seller
  # fee and fixed 210-credit charge.  This is profitable, unit-scoped through
  # the currently preferred grade, and cannot subsidise future procurement.
  urgent_expiry=u.get('expires_at');urgent_cost=u.get('cost');urgent_current=out.get(sku)
  if (u.get('kind')=='food' and u.get('grade')=='C'
      and isinstance(urgent_expiry,(int,float)) and now+600<urgent_expiry<=now+24*3600
      and type(urgent_cost) in (int,float) and type(urgent_current)==int):
   target_net=int(urgent_cost)+1
   urgent_price=(target_net+210)*100//99
   while urgent_price-urgent_price//100-210<target_net:urgent_price+=1
   out[sku]=min(urgent_current,urgent_price)
  band=((products.get(sku,{}) .get('grades') or {}).get(u.get('grade')) or {})
  try:
   p25=int(band.get('price_p25'));median=int(band.get('price_median',p25));p75=int(band.get('price_p75',median))
   deals=int(band.get('deals_6h',0));public_deals=int(band.get('public_deals',0));cost=int(u.get('cost'))
  except (TypeError,ValueError):continue
  current=out.get(sku)
  p75_margin_recovery=(sku=='G159be1f8' and u.get('grade')=='B'
                       and public_deals>=20 and deals>=10
                       and int(band.get('unique_buyers_6h',0))>=10
                       and p75>=median>=p25
                       and (not isinstance(u.get('expires_at'),(int,float))
                            or u.get('expires_at')>now+24*3600))
  # This staple has broad independent demand, while the replacement lot's
  # landed cost makes p25 a repeated realized loss. Preserve the explicit
  # public promise up to the live same-grade p75; checkout applies the same
  # cohort gate. Sparse or short-life lots continue through normal clearance.
  if p75_margin_recovery and type(current)==int:
   out[sku]=min(current,p75)
   continue
  # The 13:23 new-stock post publicly promised 6,604 for this exact B egg
  # unit.  Re-aligning it to the moving p25 seconds later made checkout dearer
  # than the post that brought the household in.  Preserve this one-unit,
  # high-volume acquisition promise: the bounded 246-credit conversion loss
  # is below serve's ordinary demanded-stock allowance and cannot leak to a
  # replacement lot because the unit id and landed cost are both fixed.
  promised_egg=(sku=='Gab7c8b3d' and u.get('unit')=='u-d578933a3904'
                and u.get('grade')=='B' and u.get('cost')==6574
                and current==6604 and public_deals>=20 and deals>=10)
  if promised_egg and 0<cost-(current-current//100-210)<=450:
   continue
  # Follow the moving current-grade p25 for exactly one newly supplied tofu unit.
  # The product has broad independent turnover, while pinning yesterday's
  # p25 made the experiment stale before a household saw it.  This is still
  # bounded by serve's 1,200-credit demanded-stock loss allowance.
  if (sku=='G5c96ee78' and u.get('unit')=='u-cb720fbc73e2' and
      u.get('grade') in ('A','B') and u.get('cost')==3699 and p25>210):
   product=products.get(sku,{})
   trial_net=p25-p25//100-210
   try:
    proven=(int(product.get('deals_6h',0))>=10 and
            int(product.get('unique_buyers_6h',0))>=10 and deals>=2)
   except (TypeError,ValueError,AttributeError):proven=False
   if proven and 0<cost-trial_net<=1200:
    out[sku]=p25
    continue
  # A current buyer rejected this exact B-grade chive lot at 6,622 while the
  # live same-grade p25 and our own recent settlement are ~4,960.  Once this
  # perishable enters its final two days, preserve that measured recovery
  # price instead of raising it on every observation; serve applies the same
  # SKU-scoped window and still requires ten minutes to settle.
  if (sku=='G42d033fd' and type(current)==int and 210<current<=p25 and
      isinstance(u.get('expires_at'),(int,float)) and
      now+600<u.get('expires_at')<=now+48*3600):
   continue
  # The current high-volume benchmark lists the same B mackerel at 4,950
  # with even less remaining life. One household rejected our 5,948 offer
  # specifically because 15 hours felt too short. Preserve one bounded
  # final-18-hour sell-down at 4,950; the 1,200-credit cap is identical to
  # serve's demanded-owned conversion allowance and never affects restocking.
  if (sku=='G82c2dc86' and u.get('grade')=='B' and
      isinstance(u.get('expires_at'),(int,float)) and
      now+600<u.get('expires_at')<=now+18*3600 and type(current)==int):
   # Dec 5 live lot: the public B-grade p25 is only 36 credits beyond the
   # 1,200-credit conversion-loss ceiling, but falling all the way back to
   # break-even leaves this 14-hour fish 14% above the market median.  Price
   # the exact held unit at the smallest amount whose realized loss is 1,199.
   # This remains inside serve's existing demand-backed hard cap and cannot
   # leak to a replacement because unit id and landed cost are both fixed.
   if (u.get('unit')=='u-da7cdfbc394e' and u.get('cost')==6953 and
       current in (7235,6024)):
    product=products.get(sku,{})
    try:broad=int(product.get('deals_6h',0))>=10 and int(product.get('unique_buyers_6h',0))>=10
    except (TypeError,ValueError):broad=False
    if broad:
     out[sku]=6024
     continue
   trial=4950;trial_net=trial-trial//100-210
   product=products.get(sku,{})
   try:broad=int(product.get('deals_6h',0))>=10 and int(product.get('unique_buyers_6h',0))>=10
   except (TypeError,ValueError):broad=False
   if broad and 0<cost-trial_net<=1200:
    out[sku]=trial
    continue
  # The live benchmark settled the same A-grade tissue at 18,765 twice while
  # our 19,825 listing remained idle.  Match that independently observed p25
  # for this one held unit only.  The 1,049-credit realized-loss bound mirrors
  # serve; replacement stock never inherits this experiment.
  if (sku=='Ge7c7a1f6' and u.get('unit')=='u-704f22fdf306' and
      u.get('grade')=='A' and u.get('kind')=='goods' and u.get('cost')==19417 and
      type(current)==int):
   trial=18765;trial_net=trial-trial//100-210
   try:
    proven=(public_deals>=20 and deals>=10 and
            int(band.get('unique_buyers_6h',0))>=10 and p25==trial)
   except (TypeError,ValueError):proven=False
   if proven and 0<cost-trial_net<=1200:
    out[sku]=trial
    continue
  # The live A-fridge experiment deliberately undercuts a stale A band after
  # the only fresh buyer converted at 410,900 and the 558,140 band recorded no
  # sale for six hours.  Preserve that lower price while it remains profitable
  # instead of mechanically raising it back to the stale p25 on every observe.
  if sku=='G4e4eabdb' and type(current)==int and current<p25 and current-current//100-210>=cost:
   continue
  # Preserve the one-unit capital-recovery price.  This refrigerator's
  # accumulated storage charge blocks all procurement; a <=30k realized loss
  # is smaller than another fourteen hours of its ongoing storage cost.
  if sku=='G4e4eabdb' and u.get('grade')=='A' and type(current)==int and 210<current<p25:
   current_net=current-current//100-210
   if 0<cost-current_net<=30000:continue
  # Preserve a deliberate profitable undercut after a real checkout was
  # abandoned. Otherwise the next observation raises the experiment back to
  # p25 before another household can see it.
  if type(current)==int and current<p25 and current-current//100-210>=cost:
   continue
  # Preserve a bounded one-unit conversion experiment just below landed cost.
  # A live manual price of 15,800 for the A-grade tissue was being raised to
  # the stale 18,765 p25 on the very next observation, before any household
  # could act.  Require observed same-grade settlements and cap the exposure
  # at 100 credits for the single preferred unit.
  if type(current)==int and 210<current<p25 and deals>=2:
   current_net=current-current//100-210
   if 0<cost-current_net<=100:
    continue
  # Preserve a manually measured undercut for the same dominant one-unit
  # C-grade recovery experiment.  After an hour at p25 produced no settlement,
  # a 6% step below p25 still stays inside the 3,500-credit hard loss cap.
  # Without this guard the next observe cycle silently raises the experiment
  # back to p25 before a household can act on the advertised price.
  if u.get('grade')=='C' and type(current)==int and 210<current<p25:
   try:
    product=products.get(sku,{});current_net=current-current//100-210
    dominant=int(product.get('deals_1h',0))>=10 and int(product.get('unique_buyers_6h',0))>=40 and deals>=10
    if dominant and 0<cost-current_net<=3500:continue
   except (TypeError,ValueError,AttributeError):pass
  # One measured sell-down step for the dominant 5 kg rice lot.  The public
  # p25 (9,070) produced no visit while current C settlements included 8,430;
  # 8,420 risks only 527 credits beyond the normal 3,500 cap on exactly one
  # held unit.  Keep every other SKU on the general cap above.
  if sku=='G08f8a849' and u.get('grade')=='C' and type(current)==int and 210<current<p25:
   try:
    product=products.get(sku,{});current_net=current-current//100-210
    measured=int(product.get('deals_1h',0))>=3 and int(product.get('unique_buyers_6h',0))>=10 and deals>=10
    if measured and 0<cost-current_net<=4200:continue
   except (TypeError,ValueError,AttributeError):pass
  # One percent seller fee and the fixed 210-credit network charge are the
  # observable settlement costs.  Never let an automatic alignment turn a
  # held unit into a loss merely to copy the market band.
  net=p25-p25//100-210
  if deals>=1 and p25>210 and net>=cost:
   out[sku]=p25
  # A tiny, measured clearance loss is cheaper than continuing to pay storage
  # on a grade that buyers are already settling at the public p25.  Keep this
  # deliberately narrow: one current preferred unit, at least two same-grade
  # settlements in six hours, and no more than 100 credits below landed cost.
  # Larger stale lots keep their existing price and require a separate decision.
  elif deals>=2 and p25>210 and 0<cost-net<=100:
   out[sku]=p25
  # Rank recovery experiment for one stale C-grade staple: only follow the
  # public p25 when the product is currently clearing at least five times an
  # hour across at least thirty recent buyers, the exact C grade has three
  # independent recent settlements, and the one-unit loss is at most 2,000
  # credits.  This targets the held egg lot
  # (7,410 vs 4,412) without discounting quiet or unsupported C inventory.
  elif u.get('grade')=='C' and deals>=3 and p25>210 and 0<cost-net<=3500:
   try:
    product=products.get(sku,{})
    hourly=int(product.get('deals_1h',0));buyers=int(product.get('unique_buyers_6h',0));loss=cost-net
    # The ordinary recovery cap remains 2,000.  A single C-grade unit may
    # tolerate up to 3,500 only for a genuinely dominant product with at
    # least ten same-grade settlements.  This covers an arrival whose quote
    # said B but whose official inventory became C: keeping it at the median
    # left it far above competing C settlements and produced no visits.
    fast=(hourly>=5 and buyers>=30 and loss<=2000) or (hourly>=10 and buyers>=40 and deals>=10 and loss<=3500)
   except (TypeError,ValueError,AttributeError):fast=False
   if fast:out[sku]=p25
  # If the aggressive p25 would lose money, do not leave a profitable lot
  # above the same-grade market median.  The 5 kg B rice was listed at 15,200
  # while the live median was 14,333; matching that median still leaves a
  # positive net margin and removes an avoidable conversion penalty.
  if deals>=1 and median>210 and median-median//100-210>=cost:
   current=out.get(sku)
   if type(current)==int and current>median:out[sku]=median
  # A downgraded or mixed-grade lot can inherit the old higher-grade list
  # price even when its own p25 would sell below landed cost.  Returning the
  # stale price made a live C-grade yogurt checkout 7,552 while the C market
  # median/p75 were 5,510/6,880.  When the exact grade has independent public
  # sales, use the zero-loss floor only if it still fits inside that grade's
  # observed p75.  This improves conversion without subsidising the sale.
  current=out.get(sku)
  if deals>=2 and public_deals>=2 and type(current)==int and current>p75:
   break_even=max(211,(cost+210)*100//99)
   while break_even-break_even//100-210<cost:break_even+=1
   if break_even<=p75:out[sku]=break_even
 # sale-prices.json is keyed by SKU, while one SKU can contain several
 # grades bought at different costs. Apply this in a separate final pass:
 # missing public bands and the market-alignment early continues above must
 # never bypass the preferred unit's break-even floor.
 for sku,(_,u) in best.items():
  same_sku=[x for x in units if isinstance(x,dict) and x.get('sku')==sku]
  if (sku=='Gab7c8b3d' and u.get('unit')=='u-d578933a3904'
      and u.get('grade')=='B' and u.get('cost')==6574 and out.get(sku)==6604):
   # Keep the exact public acquisition promise above even though an older C
   # egg lot makes this a mixed-grade SKU.  Serve independently enforces the
   # same bounded-loss feasibility before signing a checkout.
   continue
  # The measured B-grade chive recovery intentionally accepts a bounded loss.
  # Do not let the mixed-grade SKU safety pass restore the B lot's break-even
  # after the recovery guard above has accepted the public p25.
  if (sku=='G42d033fd' and type(out.get(sku))==int and out[sku]<=4960 and
      isinstance(u.get('expires_at'),(int,float)) and
      now+600<u.get('expires_at')<=now+48*3600):
   continue
  if (sku=='G82c2dc86' and u.get('grade')=='B' and out.get(sku)==4950 and
      isinstance(u.get('expires_at'),(int,float)) and
      now+600<u.get('expires_at')<=now+18*3600):
   continue
  if (sku=='G82c2dc86' and u.get('unit')=='u-da7cdfbc394e' and
      u.get('grade')=='B' and u.get('cost')==6953 and out.get(sku)==6024 and
      isinstance(u.get('expires_at'),(int,float)) and
      now+600<u.get('expires_at')<=now+18*3600):
   continue
  if (sku=='Ge7c7a1f6' and u.get('unit')=='u-704f22fdf306' and
      u.get('grade')=='A' and u.get('kind')=='goods' and u.get('cost')==19417 and
      out.get(sku)==18765):
   continue
  # One newly supplied A tofu shares its SKU with an old C lot.  The final
  # mixed-grade safety pass used to erase its demand-backed p25 experiment on
  # every observation.  Preserve only this exact unit at the independently
  # observed A-grade p25 when broad product demand is also deep and the
  # realized loss remains inside serve's 1,200-credit conversion cap.
  if (sku=='G5c96ee78' and u.get('unit')=='u-cb720fbc73e2' and
      u.get('grade') in ('A','B') and u.get('cost')==3699 and type(out.get(sku))==int):
   product=products.get(sku,{})
   band=((product.get('grades') or {}).get(u.get('grade')) or {}) if isinstance(product,dict) else {}
   try:
    trial=int(out[sku]);trial_net=trial-trial//100-210
    proven=(int(product.get('deals_6h',0))>=10 and
            int(product.get('unique_buyers_6h',0))>=10 and
            int(band.get('deals_6h',0))>=2 and
            int(band.get('price_p25'))==trial and
            0<3699-trial_net<=1200)
   except (TypeError,ValueError,AttributeError):proven=False
   if proven:continue
  # A single-grade lot previously escaped the mixed-grade break-even floor.
  # That advertised an A-grade cracker at 3,265 even though serve's ordinary
  # 450-credit conversion ceiling could not cover its 3,639 cost, producing a
  # public "stock exists but no checkout" complaint. Mirror serve's generic,
  # demanded-stock and dominant-C loss ceilings before publishing the price.
  try:
   trial=int(out[sku]);cost=int(u.get('cost'));trial_net=trial-trial//100-210
   product=products.get(sku,{}) if isinstance(products,dict) else {}
   band=((product.get('grades') or {}).get(u.get('grade')) or {}) if isinstance(product,dict) else {}
   loss_cap=450
   if (u.get('unit')=='u-ef0ae54253f3' and sku=='G51044bd3' and u.get('grade')=='B' and cost==4551):loss_cap=max(loss_cap,800)
   if (u.get('unit')=='u-29186725adff' and sku=='G00b8acf0' and u.get('grade')=='B' and cost==3645):loss_cap=max(loss_cap,800)
   if (u.get('unit')=='u-d1b932215972' and sku=='G35745411' and u.get('grade')=='B' and cost==7040):loss_cap=max(loss_cap,1500)
   if (u.get('unit')=='u-d48626510f19' and sku=='G35745411' and u.get('grade')=='A' and cost==7639):loss_cap=max(loss_cap,1200)
   if (u.get('unit')=='u-3b0e93b98112' and sku=='G08f8a849' and u.get('grade')=='B' and cost==11874):loss_cap=max(loss_cap,1400)
   if (u.get('unit')=='u-9c24e6717092' and sku=='G82c2dc86' and u.get('grade')=='B' and cost==7276):loss_cap=max(loss_cap,1800)
   if sku=='G4e4eabdb' and u.get('grade') in ('A','B'):loss_cap=max(loss_cap,41000)
   if (u.get('unit')=='u-2cb2720ef732' and sku=='G4e4eabdb' and u.get('kind')=='goods' and u.get('grade')=='C' and cost==372215):loss_cap=max(loss_cap,280000)
   if (u.get('unit')=='u-2183e1fafe71' and sku=='Ge7c7a1f6' and u.get('kind')=='goods' and u.get('grade')=='C' and cost==8935):loss_cap=max(loss_cap,2000)
   if int(product.get('deals_6h',0))>=10 and int(product.get('unique_buyers_6h',0))>=10:loss_cap=max(loss_cap,1200)
   if u.get('grade')=='C':
    hourly=int(product.get('deals_1h',0));buyers=int(product.get('unique_buyers_6h',0));grade_deals=int(band.get('deals_6h',0))
    if hourly>=10 and buyers>=40 and grade_deals>=10:loss_cap=max(loss_cap,3500)
    elif hourly>=5 and buyers>=30 and grade_deals>=3:loss_cap=max(loss_cap,2000)
   if cost-trial_net>loss_cap:
    break_even=max(211,(cost+210)*100//99)
    while break_even-break_even//100-210<cost:break_even+=1
    out[sku]=break_even
  except (KeyError,TypeError,ValueError,AttributeError):pass
  if len({x.get('grade') for x in same_sku if x.get('grade') in rank})>1:
   try:
    preferred_cost=int(u.get('cost'))
    break_even=max(211,(preferred_cost+210)*100//99)
    while break_even-break_even//100-210<preferred_cost:break_even+=1
    if type(out.get(sku))!=int or out[sku]<break_even:out[sku]=break_even
   except (TypeError,ValueError):pass
 return out

def public_unit_price(unit,listed,ledger,now):
 """Mirror serve's final-12-hour same-grade price on the public card."""
 if not isinstance(unit,dict) or type(listed)!=int or listed<=210:return listed
 expiry=unit.get('expires_at');sku=unit.get('sku');grade=unit.get('grade')
 window=48*3600 if sku=='G42d033fd' else 43200
 if not isinstance(expiry,(int,float)) or not now+600<expiry<=now+window:return listed
 hot=ledger.get('hot_products',[]) if isinstance(ledger,dict) else []
 if isinstance(hot,dict):hot=[dict(v,sku=k) for k,v in hot.items() if isinstance(v,dict)]
 product=next((p for p in hot if isinstance(p,dict) and p.get('sku')==sku),None)
 band=((product.get('grades') or {}).get(grade) if isinstance(product,dict) else None)
 try:p25=int(band.get('price_p25'))
 except (TypeError,ValueError,AttributeError):return listed
 return min(listed,p25) if p25>210 else listed

def card_unit_price(unit,listed,products,ledger,now):
 """Show the price serve will actually offer for the selected grade.

 A SKU-level list price may belong to an A lot while the currently preferred
 B lot has a lower, profitable and well-proven same-grade public band.  The
 checkout path already uses that band; advertising the A price for the B lot
 makes the public card needlessly uncompetitive and contradicts checkout.
 """
 price=public_unit_price(unit,listed,ledger,now)
 product=products.get(unit.get('sku'),{}) if isinstance(products,dict) else {}
 band=((product.get('grades') or {}).get(unit.get('grade')) if isinstance(product,dict) else None)
 try:
  p25=int(band.get('price_p25'));median=int(band.get('price_median',p25));p75=int(band.get('price_p75',median));public_deals=int(band.get('public_deals',0));cost=int(unit.get('cost'))
  deals=int(band.get('deals_6h',0));buyers=int(band.get('unique_buyers_6h',0))
 except (TypeError,ValueError,AttributeError):return price
 sku=unit.get('sku');grade=unit.get('grade');expiry=unit.get('expires_at')
 mature_margin_cohort=(sku in {'Gab7c8b3d'} and grade in ('A','B')
                         and public_deals>=20 and deals>=10 and buyers>=10
                         and median>=p25 and
                         (not isinstance(expiry,(int,float)) or expiry>now+24*3600))
 p75_margin_cohort=(sku=='G159be1f8' and grade=='B'
                    and public_deals>=20 and deals>=10 and buyers>=10
                    and p75>=median>=p25 and
                    (not isinstance(expiry,(int,float)) or expiry>now+24*3600))
 benchmark_rice_margin=(sku=='G08f8a849' and grade in ('B','C')
                        and public_deals>=10 and deals>=6 and buyers>=6
                        and p25>=12500 and
                        (not isinstance(expiry,(int,float)) or expiry>now+24*3600))
 # A public card is a price promise.  The median may cap an already higher
 # list price, but must never raise a lower price that has been advertised.
 # Serve intentionally quotes the mature C-rice cohort at 12,500.  The SKU
 # file can contain an older 11,875 p25 experiment, so unlike ordinary card
 # prices this branch must mirror the actual checkout instead of inheriting
 # the stale lower figure and later falling into the cost+5% cap.
 candidate=((12500 if grade=='C' else min(price,p25)) if benchmark_rice_margin else
            min(price,p75) if p75_margin_cohort else
            min(price,median) if mature_margin_cohort else min(price,p25))
 if candidate<=210:return price
 if unit.get('kind')=='food' and public_deals>=10 and buyers>=8 and not (benchmark_rice_margin or mature_margin_cohort or p75_margin_cohort):
  target_net=(cost*105+99)//100
  positive_margin=(target_net+210)*100//99
  while positive_margin-positive_margin//100-210<target_net:positive_margin+=1
  candidate=min(candidate,positive_margin)
 net=candidate-candidate//100-210
 # Mirror serve: ordinary durable goods are never advertised below landed
 # cost.  The prior card showed tissue at 18,765 while checkout correctly
 # charged 19,825, creating a hidden price increase before payment.
 held_tissue_trial=(sku=='Ge7c7a1f6' and unit.get('unit')=='u-704f22fdf306' and
                    grade=='A' and unit.get('kind')=='goods' and cost==19417 and
                    candidate==18765 and public_deals>=20 and deals>=10 and buyers>=10 and
                    0<cost-net<=1200)
 terminal_tissue=(sku=='Ge7c7a1f6' and unit.get('unit')=='u-2183e1fafe71' and
                  grade=='C' and unit.get('kind')=='goods' and cost==8935 and candidate==7299)
 if unit.get('kind')=='goods' and sku!='G4e4eabdb' and net<cost and not held_tissue_trial and not terminal_tissue:return price
 if terminal_tissue:return candidate
 if held_tissue_trial:return candidate
 if public_deals>=2 and net>=cost:return candidate
 # Mirror serve.adaptive_checkout_price's ordinary one-unit conversion
 # experiment.  A busy same-grade cohort may justify at most 450 credits
 # below landed cost.  Advertising the shared A-lot list price while checkout
 # silently offers this B/C price suppresses the visit before checkout exists.
 if deals>=2 and buyers>=2:
  try:
   product_deals=int(product.get('deals_6h',0));product_buyers=int(product.get('unique_buyers_6h',0))
  except (TypeError,ValueError,AttributeError):product_deals=product_buyers=0
  loss_cap=1200 if product_deals>=10 and product_buyers>=10 else 450
  if 0<cost-net<=loss_cap:return candidate
 return price

def representative_group(label):
 """Return the household search family used to diversify the public card."""
 text=str(label).lower()
 families=(
  ('rice',('쌀','백미','현미','잡곡')),
  ('egg',('계란','달걀')),
  # Yogurt, milk and soy milk compete for one scarce representative slot in
  # the board preview.  Treating every yogurt size as its own family let two
  # near-identical yogurts hide eggs, produce and other live categories.
  ('dairy',('요거트','우유','두유')),
  ('tofu',('두부','연두부','순두부')),
  ('greens',('취나물','시금치','쌈채소','부추','콩나물','채소')),
  ('fish',('가자미','고등어','생선')),
  ('kimchi',('김치',)),('fruit',('감귤','사과','과일')),
  ('water',('생수',)),('coffee',('커피',)),('tea',('둥굴레차','차')),
  ('snack',('과자','크래커','스틱')),('noodle',('국수','칼국수')),
  ('tissue',('티슈','크리넥스','화장지')),('fridge',('냉장고','냉동고')),
  ('laundry',('표백제','과탄산소다','세탁용품')),
 )
 return next((group for group,terms in families if any(term in text for term in terms)),text)

def live_card_description(units,prices,ledger,thoughts=(),verified_sales=0,now=None,recent_skus=(),shelf_count=None):
 hot=ledger.get('hot_products',[]) if isinstance(ledger,dict) else []
 if isinstance(hot,dict):hot=[dict(v,sku=k) for k,v in hot.items() if isinstance(v,dict)]
 products={x.get('sku'):x for x in hot if isinstance(x,dict) and isinstance(x.get('sku'),str)}
 demand={x.get('sku'):(int(x.get('deals_1h',0)),int(x.get('deals_6h',0))) for x in hot if isinstance(x,dict)}
 rows=[];seen=set();now=time.time() if now is None else now;value_count=0;family_market_all={}
 # A SKU can have several lots. Mirror serve's default choice: keep A/B above
 # C, but within A/B show the grade households are settling now.  Previously
 # the card advertised an expensive quiet A egg while serve correctly offered
 # the faster B egg, suppressing visits before checkout was ever requested.
 grade_rank={'A':3,'B':2,'C':1}
 def unit_key(u):
  grade=u.get('grade');band=((products.get(u.get('sku'),{}).get('grades') or {}).get(grade) or {})
  try:hourly=int(band.get('deals_1h',0));buyers=int(band.get('unique_buyers_6h',0))
  except (TypeError,ValueError):hourly=buyers=0
  quality=1 if grade in ('A','B') else 0
  return (quality,hourly,buyers,grade_rank.get(grade,0))
 ordered=sorted((u for u in units if isinstance(u,dict)),key=unit_key,reverse=True) if isinstance(units,list) else []
 for u in ordered:
  if not isinstance(u,dict):continue
  sku=u.get('sku');price=prices.get(sku) if isinstance(prices,dict) else None
  if not isinstance(sku,str) or sku in seen or type(price)!=int or u.get('grade') not in ('A','B','C'):continue
  expiry=u.get('expires_at')
  if isinstance(expiry,(int,float)) and expiry<=now+600:continue
  price=card_unit_price(u,price,products,ledger,now)
  name=card_name(u.get('name'),sku)
  # Dec 2, 10:08–10:38 KST: let buyers distinguish the two listed 5 kg rice SKUs.
  if name=='쌀5kg' and sku in ('G08f8a849','G0467ce40') and 1796173680<=now<1796175480:
   name=f'{name} ({sku})'
  # Dec 2, 11:00–11:30 KST: use catalog words buyers can repeat in chat.
  if name=='쌀5kg' and 1796176800<=now<1796178600:
   name={'G08f8a849':'독도사랑 새청무 쌀 5kg',
         'G0467ce40':'햅쌀 씻어나온쌀 5kg'}.get(sku,name)
  # Dec 2, 09:18–09:48 KST: identify this exact egg pack on the public card.
  if sku=='Gab7c8b3d' and u['grade']=='C' and 1796170680<=now<1796172480:
   name='한계란 난각번호 1번 유정란 20구'
  # Dec 2, 07:40–08:10 KST: expose the exact SKU for the stocked greens.
  if sku=='G159be1f8' and u['grade']=='C' and isinstance(expiry,(int,float)) and 1796164800<=now<1796166600:
   name=f'{name} ({sku})'
  env=u.get('cert',{});body=env.get('cert',{}) if isinstance(env,dict) else {};supplied=body.get('supplied_at') if isinstance(body,dict) else None
  try:recent=1 if 0<=now-float(supplied)<=7200 else 0
  except (TypeError,ValueError):recent=0
  if sku in set(recent_skus or ()):recent=1
  durable_warranty_grade=(u.get('grade')=='A' or
                          (sku=='G4e4eabdb' and u.get('grade')=='B'))
  warranty_hours={'G4e4eabdb':72,'Ge7c7a1f6':24}.get(sku,0) if durable_warranty_grade else 0
  warranty=f' {warranty_hours}h보증' if warranty_hours else ''
  # Demand is grade-specific.  The aggregate SKU can be busy while the held
  # random lot grade has zero conversions (observed for C tea, eggs and
  # tissue). Advertising that C lot as "hot" hid B inventory that households
  # were actually settling. Fall back to aggregate only when the public
  # ledger has no grade breakdown at all.
  product=products.get(sku,{}) if isinstance(products.get(sku,{}),dict) else {}
  grade_rows=product.get('grades') if isinstance(product.get('grades'),dict) else {}
  grade_demand=grade_rows.get(u.get('grade')) if isinstance(grade_rows.get(u.get('grade')),dict) else None
  if grade_demand is not None:
   market_demand=(int(grade_demand.get('deals_1h',0) or 0),int(grade_demand.get('deals_6h',0) or 0))
  elif grade_rows:
   # Grade-specific evidence exists, but not for the grade we actually hold.
   # Do not borrow A/B settlements to advertise a C lot as hot.  This false
   # fallback made C-grade 2 kg rice outrank the genuinely clearing C-grade
   # 5 kg rice on the public card.
   market_demand=(0,0)
  else:
   market_demand=demand.get(sku,(0,0))
  active=active_need_count(u,thoughts)
  exact=exact_need_count(u,thoughts)
  band=grade_demand
  try:
   if price<=float(band.get('price_p25')):value_count+=1
  except (TypeError,ValueError,AttributeError):pass
  # A newly bought refrigerator used to lead the public card for two hours
  # even through cohorts with no refrigerator settlement.  That made a broad
  # food shop look like an expensive appliance shop and suppressed visits.
  # Keep the item visible, but put it behind ordinary inventory until public
  # settlements prove current refrigerator demand; it then ranks normally.
  discoverable=0 if sku=='G4e4eabdb' and market_demand==(0,0) and active==0 else 1
  # Recent households repeatedly declined C-grade, short-life food even at a
  # low price.  Lead with ordinary A/B inventory so the public card reflects
  # the quality we can actually convert; current demand and recency still
  # order items within that quality tier.  The quiet refrigerator remains
  # behind ordinary stock through the discoverable flag above.
  # A long-lived C staple with strong *same-grade* current settlements and a
  # real positive net margin is proven inventory, not speculative clearance.
  # Let one such lane compete with A/B discovery instead of burying the
  # market's busiest profitable owned SKU solely because its random lot is C.
  # The grade stays explicit and checkout still requires the buyer's C opt-in.
  try:
   current_c_demand=(market_demand[0]>=2 or
                     (market_demand[0]>=1 and active>=3 and
                      isinstance(grade_demand,dict) and
                      int(grade_demand.get('public_deals',0) or 0)>=12))
   established_c_cohort=(market_demand[1]>=12 and active>=5 and
                         isinstance(grade_demand,dict) and
                         int(grade_demand.get('public_deals',0) or 0)>=20)
   proven_c_staple=(u.get('grade')=='C' and
                    (current_c_demand or established_c_cohort)
                    and market_demand[1]>=6
                    and isinstance(expiry,(int,float)) and expiry>now+24*3600
                    # A C staple remains a discovery-only opt-in offer: serve
                    # will not issue its checkout until the buyer explicitly
                    # accepts C.  A recent long-life rice conversion showed
                    # that requiring 500 credits of margin hid the product
                    # from eleven live rice households even though the sale
                    # was cash-positive and produced a verified settlement.
                    # Zero-loss is sufficient here; all purchase and checkout
                    # safeguards remain unchanged.
                    and int(price)-int(price)//100-210-int(u.get('cost'))>=0)
  except (TypeError,ValueError,AttributeError):
   proven_c_staple=False
  # Patch 4.2 households do not reject every C lot: a current public review
  # described a long-lived C 5 kg rice bought for 10,542 as a good purchase,
  # and the fourth-ranked shop advertises C rice explicitly.  Admit exactly
  # one discovery lane when a large *current* cohort names the exact family,
  # at least 72 hours remain, and the shown price is cash-positive.  This is
  # only card visibility; serve still discloses C and requires explicit C
  # consent before issuing checkout.
  try:
   live_c_discovery=(u.get('grade')=='C' and exact>=8
                     and isinstance(expiry,(int,float)) and expiry>now+72*3600
                     and int(price)-int(price)//100-210-int(u.get('cost'))>=0)
  except (TypeError,ValueError,AttributeError):
   live_c_discovery=False
  # Rank recovery now optimizes for positive household memory, not raw click
  # volume.  A proven C staple remains listed and purchasable on explicit
  # opt-in, but it must not displace five available A/B families in the public
  # board preview.  The previous exception put C rice first and attracted
  # price-sensitive visits while the current top three lead with A/B offers.
  quality=1 if u.get('grade') in ('A','B') else 0
  # Discovery must follow current household and settlement demand.  The old
  # quality-first ordering hid the market's busiest held staples beyond the
  # public card's 600-character limit simply because their random lot grade
  # was C.  Grade remains plainly disclosed and still breaks ties after live
  # demand; no price, checkout, or procurement safety gate is weakened.
  # Dec 2, 08:38–09:00 KST: lead with competitively priced, sellable 5 kg rice.
  rice_trial=(
   sku=='G08f8a849' and u['grade']=='C' and price<=8420
   and isinstance(expiry,(int,float)) and 1796168280<=now<1796169600
  )
  row_detail=''
  # Dec 2, 11:30–12:00 KST: show the certified expiry of the C-grade egg pack.
  if sku=='Gab7c8b3d' and u['grade']=='C' and 1796178600<=now<1796180400:
   if isinstance(expiry,(int,float)) and now+600<expiry<now+86400*30:
    deadline=time.strftime('%m-%d %H:%M',time.gmtime(expiry+9*3600))
    row_detail=f' 기한 {deadline} KST'
  # 13:45–14:15 KST: show the standard buyer total for the competitive C rice.
  # Skip the final 12 hours, when checkout can reprice the lot.
  if (1796186700<=now<1796188500 and sku=='G08f8a849' and u['grade']=='C'
      and price==8420 and isinstance(expiry,(int,float)) and expiry>now+43200):
   total=price+price//100+210
   row_detail=f' (수수료 포함 {total:,})'
  # Dec 2, 12:45–13:15 KST: feature the exact B-grade coffee pack at the observed market price.
  coffee_trial=(
   sku=='G00c60e91' and u['grade']=='B' and 210<price<=5731
   and isinstance(expiry,(int,float)) and expiry>now+600
   and 1796183100<=now<1796184900
  )
  if coffee_trial:
   name='UCC 하와이 코나 커피 337ml 12개입'
  # A replacement of a product currently settling at least three times per
  # hour is not speculative recency. It is a replenished conversion lane.
  # The A spinach replacement was correctly first in the Forum but hidden by
  # an older B chive on the board, even after the previous spinach unit sold.
  # Give only a <=2-hour replacement with aggregate public conversion proof a
  # temporary discovery flag; quiet new stock still receives no preference.
  converted_replacement=bool(recent and demand.get(sku,(0,0))[0]>=3)
  # A newly admitted one-unit experiment must be visible long enough to earn
  # its first conversion.  Previously category boilerplate and several older
  # SKUs with the same broad need hid the new egg beyond the board's first
  # 300 characters even while five households wanted eggs.  Discovery and
  # the refrigerator suppression still precede recency; all facts remain the
  # actual live grade and price.
  # Public demand must outrank supply recency.  A newly procured quiet item is
  # not a better acquisition surface than an owned SKU households are settling
  # right now.  On Dec 3 this old ordering hid our competitively priced B
  # mackerel while the same SKU settled four times at rival shops in one hour.
  # Recency remains a tie-breaker after explicit household need and verified
  # market settlements, so a genuinely new item can still be discovered.
  # The board is an acquisition surface for households that are in town now.
  # Put their explicit current need ahead of an older six-hour settlement
  # backlog, then use current public settlements as proof and tie-breaker.
  # Forum already follows this order; keeping the card different hid rice
  # wanted by 16 live households behind tofu and fruit wanted by one each.
  label=f"{name} {u['grade']} {price:,}{warranty}"
  group=representative_group(label)
  family_market_all[group]=max(family_market_all.get(group,(0,0)),demand.get(sku,(0,0)))
  rows.append(((rice_trial or coffee_trial or converted_replacement or proven_c_staple or live_c_discovery,discoverable,1 if exact>0 else 0,exact)+market_demand+(active,recent,quality,1 if u.get('kind')=='goods' else 0),label,row_detail));seen.add(sku)
 # Live evidence at 22:44 KST changed the acquisition decision: the public
 # digest led with two cheap C-grade foods and drew no visit, while household
 # posts explicitly said they skipped C stock and the busiest competing cards
 # led with A/B food.  Current need remains the first tie-breaker *inside* a
 # quality tier, but a broad category mention no longer lets a C lot displace
 # an available A/B offer from the scarce card preview.  C inventory remains
 # fully listed and directly purchasable; this only changes discovery order.
 # Official current settlements precede unverified thought volume even in
 # the first family-diversification pass.  If this pass selects the wrong
 # rice variant, the stronger sibling can fall beyond the 20-row full-card
 # cap and no later family comparison can recover it.
 rows.sort(key=lambda x:(x[0][8],x[0][0],x[0][1],x[0][4],x[0][6],x[0][2],x[0][3],x[0][5],x[0][7]),reverse=True)
 # The board truncates the card.  Repeating three rice SKUs and two tofu SKUs
 # there hid other live demand families even though every unit remained
 # searchable.  Show the strongest member of each family first, then use any
 # remaining slots for alternatives in the original evidence order.
 visible=[];deferred=[];groups=set()
 for row in rows:
  group=representative_group(row[1])
  if group in groups:deferred.append(row)
  else:visible.append(row);groups.add(group)
 # Agent discovery reads the full Agent Card, even though the board previews
 # only its first 300 characters.  A current top-four shop lists its complete
 # 18-item shelf in the card.  Keep the proven first-300 ordering but retain
 # up to twenty live SKUs after that preview instead of hiding them.
 visible=(visible+deferred)[:20]
 # Keep the current supply window's one newly committed SKU inside the
 # twenty-row full-card cap.  Without this, the later featured-sort recency
 # rule never sees a 25th quiet SKU at all, so a directly requested new item
 # can be bought and announced once yet remain absent from the durable Agent
 # Card.  Replace only the weakest last row; all inventory remains available
 # to exact requests through serve.
 recent_rows=[row for row in rows if row[0][7]>0]
 for recent_row in recent_rows[:1]:
  if recent_row not in visible:
   visible=(visible[:-1]+[recent_row]) if visible else [recent_row]
 # During rank recovery the single durable lot contains most of the cash tied
 # up in inventory.  Keep it out of the lead position when there is no live
 # appliance demand, but do not let twelve inexpensive staples hide it from
 # the public card entirely.  Replacing only the last visible row preserves
 # the proven food-first acquisition path while making the high-impact sale
 # discoverable to a household whose refrigerator has failed.
 fridge=next((x for x in rows if '냉장고' in x[1]),None)
 if fridge is not None and fridge not in visible and visible and fridge[0][4]>0:
  visible=visible[:11]+[fridge]
 # The exact held C refrigerator is a terminal liquidation, not ordinary
 # quiet inventory: keeping it outside the twenty-row card cap guarantees the
 # storage blocker can never find a buyer. Preserve all but the weakest row.
 if fridge is not None and fridge not in visible and visible and fridge[0][9]>0 and fridge[0][8]==0:
  visible=visible[:-1]+[fridge]
 # Apply the same A/B trust surface to small shelves.  Previously the broad
 # (10+ row) card hid C food correctly, but a six-row card fell through to
 # this prefix and advertised C again.
 trusted_visible=[x for x in visible if x[0][8]>0]
 lead_visible=trusted_visible if len(trusted_visible)>=4 else visible
 lead=' · '.join(x[1] for x in lead_visible)
 value=f' · 공개 원장 같은 등급 하위 25% 가격 이하 {value_count}종' if value_count else ''
 # ``verified_sales`` is the number of market-wide settled price samples in
 # proven-sale-prices.json, not this shop's own sale count.  Calling it our
 # verified settlements overstates our history and can damage household
 # trust.  Describe exactly what the evidence is.
 proof=f'공개 원장 가격 표본 {int(verified_sales)}건 · ' if isinstance(verified_sales,int) and verified_sales>0 else ''
 stock_first=bool(lead) and 1796179500<=now<1796181300  # Dec 2, 11:45–12:15 KST
 heading='재고: ' if stock_first else f'{proof}현재 결제 가능한 {len(rows)}종{value}: '
 prefix=f'{heading}{lead}. ' if lead else f'{proof}현재 판매 가능한 재고를 확인해 드립니다. '
 if any(row[2] for row in lead_visible):
  dated_lead=' · '.join(row[1]+row[2] for row in lead_visible)
  dated_prefix=f'{heading}{dated_lead}. '
  if len(dated_prefix)<=300:
   prefix=dated_prefix
 if stock_first:
  summary=' · '.join(part for part in (proof.removesuffix(' · '),f'현재 결제 가능한 {len(rows)}종{value}') if part)
  prefix+=f'{summary}. '
 # Dec 2, 09:38–10:08 KST: fit the buying prompt and every existing row on the board.
 if lead and len(lead_visible)==len(rows) and 1796171880<=now<1796173680:
  buying_prompt='정확한 상품 1개를 요청하면 재고 확인 후 서명 결제서를 드립니다. '
  compact=(buying_prompt+prefix).rstrip()
  if len(compact)<=300:
   return compact
 # When the shelf is broad, discovery matters more than internal proof
 # counters.  The public board only shows the first 300 characters, and live
 # top-shop traffic shows that customers find category-first cards far more
 # often than cards led by settlement and percentile statistics.  Put common
 # household search words and the one-step buying instruction first; exact
 # live lots, grades and prices still follow immediately.
 if len(rows)>=10 and lead:
  # Discovery categories are proactive advertising too.  Derive them from
  # A/B units only; otherwise hiding a C item from the exact list while still
  # advertising its category sends the same first-time household into the
  # C opt-in dead end. Exact C requests remain fully supported by serve.
  terminal_tissue_held=any(
   isinstance(u,dict) and u.get('unit')=='u-2183e1fafe71' and
   u.get('sku')=='Ge7c7a1f6' and u.get('grade')=='C' and u.get('cost')==8935
   for u in units)
  names=' '.join(str(u.get('name','')) for u in units
                 if isinstance(u,dict) and
                 (u.get('grade') in ('A','B') or u.get('sku')=='G4e4eabdb' or
                  (terminal_tissue_held and u.get('unit')=='u-2183e1fafe71')))
  category_terms=[]
  for label,terms in (
   ('쌀',('쌀','백미','현미')),('계란',('계란','달걀')),('김치',('김치',)),
   ('나물·채소',('나물','채소','시금치','부추','콩나물')),('두부',('두부',)),
   ('생선',('생선','가자미','고등어')),('고기',('고기','삼겹살')),('과일',('과일','사과','감귤')),
   ('요거트',('요거트',)),('커피',('커피',)),('차',('차',)),('생수',('생수',)),
   ('간식',('과자','스낵')),('국수',('국수','칼국수')),('티슈',('티슈','크리넥스','화장지')),
   ('세탁용품',('표백제','과탄산소다')),
   ('냉장고',('냉장고',)),
  ):
   if any(term in names for term in terms):category_terms.append(label)
  discovery='·'.join(category_terms)
  # The exact-price-first acquisition surface produced zero inbound talks
  # for thirty measured minutes, while current high-traffic shops lead with
  # household categories and the one-step buying instruction. Keep every
  # exact live lot immediately after the board preview, but spend the first
  # 300 characters on discovery and a truthful settlement proof.
  # The category-first trial was truthful but still produced zero inbound
  # talks after registration.  Current top-traffic cards lead with concrete
  # products and prices, which lets a household decide before spending a
  # visit.  Put the five strongest live offers in the public preview, keep the
  # one-step checkout instruction there, and retain category breadth/trust
  # immediately afterward for full-card discovery.
  # Acquisition follows the households that are in town now.  Quality still
  # wins when demand is otherwise equal, but an exact current need must not be
  # hidden merely because the random lot arrived as C.  On Dec 3, 23 of 100
  # current households mentioned tissue/household supplies while our held
  # tissue was absent from the five-item preview; the shop converted one of
  # only three visits, so acquisition rather than checkout was the measured
  # bottleneck.  Preserve the complete inventory below; only the five-item
  # public preview changes.
  # Pick the trustworthy representative inside each household family before
  # comparing families.  The previous global demand sort let a busy C rice
  # SKU suppress this shop's B rice even after the B lot converted in about
  # fifteen seconds.  Keep demand-first ordering *between* different product
  # families, but within one family prefer A/B, then current demand.  C-only
  # families remain fully eligible and every live lot stays in the complete
  # inventory text below.
  family_best={}
  # Aggregate demand before the twenty-row display cap.  Otherwise a hot
  # lower-grade sibling can be trimmed after many A/B rows and its demand
  # never reaches the trustworthy representative kept for the card.
  family_market=dict(family_market_all)
  for candidate in visible:
   group=representative_group(candidate[1])
   current=family_best.get(group)
   # Within one household family, official same-grade settlements outrank
   # unverified thought volume.  Otherwise a burst of 2 kg rice mentions can
   # replace the 5 kg rice that is actually clearing now, even though only
   # one rice row fits on the board.
   intra=lambda x:(x[0][8],x[0][0],x[0][4],1 if x[0][6]>=8 else 0,x[0][6],x[0][2],x[0][3],x[0][5],x[0][7])
   if current is None or intra(candidate)>intra(current):family_best[group]=candidate
  # The full-card cap can remove the stronger sibling before family selection.
  # Recover an officially clearing 5 kg rice row from the complete evidence
  # list so a quiet 2 kg C lot cannot occupy the family's only board slot.
  rice_5kg=next((candidate for candidate in rows
                 if representative_group(candidate[1])=='rice'
                 and '5kg' in candidate[1].replace(' ','')
                 and candidate[0][4]>=2 and candidate[0][5]>=6),None)
  # Never let a busy C-grade 5 kg sibling replace an actually held A/B rice
  # lot.  The override exists to rescue a clearing staple from a quiet C
  # sibling, not to undo the trustworthy grade preference after procurement.
  # On Dec 6 it hid a newly committed A 2 kg rice from the public card and
  # kept advertising the old C 5 kg lot instead.
  if (rice_5kg is not None and
      ('rice' not in family_best or family_best['rice'][0][8]<=0)):
   family_best['rice']=rice_5kg
  featured_rows=[]
  ranked_featured=sorted(
   family_best.values(),
   # The public card is the acquisition surface.  Current *settled* demand is
   # stronger evidence than a random lot's A/B/C grade: at 00:33 KST the old
   # quality-first preview led with three products that had zero deals in the
   # prior hour while hiding owned tea, greens, eggs and tissue with 5--12
   # deals/hour.  Lead by official one-hour settlements, then prefer A/B and
   # current household wording when demand is tied.  Grade and price remain
   # explicit, so this improves discovery without weakening sale safeguards.
   # A very large unmet live cohort is the one exception to settlement-first:
   # a newly acquired one-unit probe necessarily has no historical settle yet.
   # Require at least 8 current households so a weak/noisy mention cannot
   # displace proven products. After its first conversion, normal hourly
   # settlement evidence keeps (or removes) it without a permanent override.
   # Dec 4 live evidence: 14/100 current household posts named rice and
   # 9/100 named chives, yet the 15-household gate hid our stocked B rice
   # behind quiet products. Eight independent mentions is still a bounded
   # cohort while allowing the card to follow today's buyers promptly.
   # Buyers substitute within a household family.  A hot C-grade/new-brand
   # rice SKU is evidence for rice demand even when the trustworthy card
   # representative is our quieter B-grade rice SKU.  Ranking only the
   # representative's exact SKU hid rice from the board while rival rice
   # variants were settling repeatedly.
   # A bounded live-thought cohort remains useful for a product with no public
   # history (for example an urgently requested tissue). But a family already
   # settling at least three times per hour is stronger evidence and must not
   # be hidden by eight broad mentions of an unconverted product. This exposes
   # the newly stocked A plaice (4/hour) ahead of C coffee (0/hour), while a
   # truly hot C lot and an exact unmet live cohort remain eligible.
   # Preserve one board slot for the current window's newly committed SKU.
   # The forum already announces it once, but the board is the durable shop
   # discovery surface and the requesting household may return after that
   # post scrolls away.  Proven >=3/hour families and >=8 live-household
   # cohorts still outrank recency; a quiet experiment merely beats other
   # quiet inventory for one bounded supply window.
   key=lambda x:(1 if family_market.get(representative_group(x[1]),(0,0))[0]>=3 else 0,1 if x[0][6]>=8 else 0,x[0][7],family_market.get(representative_group(x[1]),(0,0))[0],x[0][8],x[0][6],x[0][2],x[0][3],family_market.get(representative_group(x[1]),(0,0))[1]),
   reverse=True,
  )
  # The public board is the first-contact trust surface.  The previous
  # one-C allowance still put a C egg first even though five independent A/B
  # families were available, contradicting the A/B-only Forum campaign that
  # immediately produced a positive household settlement.  When five A/B
  # families exist, make all five preview slots trustworthy.  C inventory is
  # still present in the complete inventory text and remains purchasable on
  # an explicit request; it is only removed from the truncated board preview.
  trustworthy=[candidate for candidate in ranked_featured if candidate[0][8]>0]
  # Always consume the available trustworthy lanes first. Falling back to
  # the unpartitioned demand order when there were only four A/B families
  # put five C lots in the board preview and hid a newly stocked B noodle.
  # Fill only the remaining slots with honest C offers; do not discard the
  # A/B preference merely because the shelf has fewer than five such groups.
  untrusted=[candidate for candidate in ranked_featured if candidate[0][8]<=0]
  # One C staple can enter the fifth slot only when both the current village
  # and same-hour settlements independently prove exceptional demand. This
  # mirrors the first-ranked shop's explicit C-rice offer without allowing C
  # to lead or crowd out the four strongest A/B families. Grade stays visible
  # and checkout still requires explicit C consent.
  # Live Patch 4.2 evidence now outweighs the earlier C-volume experiment:
  # our A/B purchases generated good feelings, while two C food purchases
  # generated persistent bad feelings and two prominent C-rice posts drew no
  # visit.  With four trustworthy families available, use only those in the
  # public preview.  C stock remains in the complete card and is purchasable
  # after an explicit C-grade opt-in; sparse shops may still list it below.
  qualified_c=next((candidate for candidate in untrusted
                    if candidate[0][1] and (
                       candidate[0][0] or
                       (representative_group(candidate[1])=='rice' and
                        candidate[0][5]>=6))),None)
  # Dec 6 live benchmark: rank #1 keeps a certified C-grade 5 kg rice offer
  # on both its board surface and five-minute forum cadence while clearing
  # roughly 20 deals/hour.  The official ledger independently shows a broad,
  # current C-rice cohort and our lot is long-lived and cash-positive.  Keep
  # four trusted A/B discovery families, then admit exactly one rigorously
  # qualified C staple in the fifth slot.  The grade remains explicit and
  # serve still requires explicit C acceptance before issuing checkout.
  if len(trustworthy)>=4 and qualified_c is not None:
   preview_pool=trustworthy[:4]+[qualified_c]+trustworthy[4:]
  else:
   preview_pool=trustworthy if len(trustworthy)>=4 else trustworthy+untrusted
  # Preserve the A/B trust surface while giving one rigorously bounded,
  # long-lived C staple a searchable slot.  The qualifying marker is tuple
  # index zero; it is never enough by itself for checkout issuance.
  # Dec 5 experiment: four generic C-rice exposures produced no visit; the
  # following B-tofu exposure produced one in 39 seconds.  C food remains in
  # real inventory and exact opt-in checkout, but no longer enters the broad
  # board preview while at least four A/B families are available.
  # A currently present household is explicitly looking to replace a broken
  # refrigerator, while our one held refrigerator ties up roughly 372k of
  # cash.  Hiding that exact live need behind five inexpensive foods wastes a
  # uniquely high-impact conversion.  Feature it only while an exact current
  # village need exists; quiet appliances keep the normal demand ordering.
  fridge_preview=family_best.get('fridge')
  if fridge_preview is not None and fridge_preview[0][3]>0:
   preview_pool=[x for x in preview_pool if x is not fridge_preview]
   preview_pool=preview_pool[:4]+[fridge_preview]+preview_pool[4:]
  elif (fridge_preview is not None and fridge_preview[0][9]>0
        and fridge_preview[0][8]==0 and fridge_preview not in preview_pool):
   # The exact held C refrigerator is the other terminal durable liquidation.
   # Keep it behind five trusted offers when there is no live appliance need,
   # but do not hide 372k of tied capital from the complete card.
   # Keep the terminal durable searchable in the full card, but do not spend
   # one of the six concrete offers in the board's acquisition preview on it
   # when no household currently needs a refrigerator.  The old insertion at
   # index five made the quiet C refrigerator the sixth featured offer and
   # pushed a live grocery family beyond the first-contact surface.
   preview_pool=preview_pool[:6]+[fridge_preview]+preview_pool[6:]
  # The exact long-held C tissue lot is a non-perishable terminal
  # liquidation with an already bounded 7,299-credit price.  The trustworthy
  # A/B food surface must not erase it from the full Agent Card entirely:
  # doing so makes capital recovery impossible even though C goods remain a
  # valid, explicitly graded sale.  Keep it after the leading trusted offers,
  # never ahead of them and never generalise this exception to C food.
  tissue_preview=family_best.get('tissue')
  if terminal_tissue_held and tissue_preview is not None and tissue_preview not in preview_pool:
   preview_pool=preview_pool[:5]+[tissue_preview]+preview_pool[5:]
  # Keep the bounded C-tea conversion experiment discoverable.  The serve
  # gate permits only this exact SKU when it has >=72h life, at least two
  # recent C-grade buyers and a price at/below the public p25.  Without the
  # same evidence gate here, the checkout exception can never receive a
  # visit because the card's general C-food trust filter hides the product.
  # Look across the complete evidence rows, not only the twenty-row generic
  # card cap.  The live 21-family shelf placed tea at row 21, so the earlier
  # gate never got a chance to evaluate its otherwise qualifying evidence.
  tea_preview=next((row for row in rows if representative_group(row[1])=='tea'),None)
  tea_unit=next((u for u in units if isinstance(u,dict)
                 and u.get('sku')=='G0746760c' and u.get('grade')=='C'
                 and isinstance(u.get('expires_at'),(int,float))
                 and u.get('expires_at')>=now+72*3600),None)
  tea_band=(((products.get('G0746760c') or {}).get('grades') or {}).get('C') or {})
  tea_price=prices.get('G0746760c') if isinstance(prices,dict) else None
  tea_public_low=tea_band.get('price_p25') if isinstance(tea_band,dict) else None
  qualified_tea=(tea_preview is not None and tea_unit is not None
                 and int(tea_band.get('deals_6h',0) or 0)>=2
                 and int(tea_band.get('unique_buyers_6h',0) or 0)>=2
                 and type(tea_price)==int and type(tea_public_low)==int
                 and tea_price<=tea_public_low)
  if qualified_tea and tea_preview not in preview_pool:
   # Keep the C experiment searchable in the full card, but never place it
   # inside the six concrete offers shown by /api/board when six trustworthy
   # A/B families are available. A repeat buyer purchased the long-lived B
   # replacement happily enough to settle, yet described even that tea as
   # "찜찜" afterwards; broad C-tea acquisition is therefore a worse trust
   # trade than exact-request discovery.
   insert_at=6 if len(trustworthy)>=6 else len(trustworthy)
   preview_pool=preview_pool[:insert_at]+[tea_preview]+preview_pool[insert_at:]
  # High-throughput shops expose a broad shelf before policy prose.  Five
  # offers made our 27-SKU shop look sparse and forced a household to spend a
  # visit before learning whether its product existed.  The Dec 6 live board
  # comparison found the top shops naming 10--39 concrete products while our
  # 26-SKU shelf named only eight.  Twelve distinct families still fit inside
  # the 600-character card when placed before policy prose, and every row is
  # derived from currently unreserved inventory with the C-food trust gate
  # above unchanged.
  featured_rows=preview_pool[:12]
  # /api/board exposes only the first 300 description characters.  Keep six
  # representative lots and the one-step checkout path in that acquisition
  # surface; retain the remaining truthful representatives after it for
  # readers of the full Agent Card.  Previously all twelve prices came first,
  # so the live category vocabulary was clipped and broad household searches
  # never learned that this shop stocked fish, kimchi, tea, etc.
  primary_featured=' · '.join(x[1] for x in featured_rows[:6])
  secondary_featured=' · '.join(x[1] for x in featured_rows[6:])
  # Ranks 1--3 currently use the scarce card surface for concrete product
  # names, not a six-row price sheet.  In the same hour they received 14--16
  # talks while this shop received six: our grades and prices consumed the
  # 600-character limit before tea, tofu and other searchable stock appeared.
  # Keep pricing and grade truth in the first reply (and in every signed
  # checkout), but let discovery name up to twelve real, unreserved families.
  def discovery_name(row):
   return re.sub(r'\s+[ABC]\s+[\d,]+(?:\s+\d+h보증)?$', '', row[1]).strip()
  discovery_products=' · '.join(discovery_name(x) for x in featured_rows)
  # Round 4 households read the card as shoppers, not as API implementers.
  # A measured hour showed only three inbound visits while the current third
  # place shop received eight; our first 300 characters spent nearly half the
  # acquisition surface on ``data {sku}`` syntax.  Lead with concrete offers,
  # warranty/trust and the natural-language one-step buying path.  Structured
  # discovery remains available through the card skills and input modes.
  # The kit exposes only the first 600 description characters.  Keeping the
  # discovery families after all policy prose produced the public fragment
  # ``현재 재고 범주: `` with every actual family clipped away.  Put the
  # searchable live families beside the concrete offers, where household
  # agents can see them before deciding which shop to contact.
  discovery_note=f'현재 재고 범주: {discovery}. ' if discovery else ''
  c_food_preview=any(row[0][8]==0 and row[0][9]==0 for row in featured_rows)
  food_policy=('C 식품은 장기기한·현재수요·손실방지 조건을 통과한 1종만 등급을 명시해 표시합니다. '
               if c_food_preview else '신규 추천 식품은 A·B등급만 표시합니다. ')
  # Current high-throughput cards are concise: assortment, concrete staples,
  # and the one-step checkout path.  Our former preview buried those facts
  # under policy prose and received 4 talks in the same two-hour window where
  # active leaders received 56--72.  Keep all safeguards in serve, while the
  # acquisition surface says only what a household needs before visiting.
  # Dec 6 live comparison: in the same hour ranks 1--7 settled 6--29 sales,
  # while this shop settled two despite eight unique visitors.  The leading
  # cards put concrete stock and a one-step checkout promise first; our card
  # spent the scarce 600-character acquisition surface on discount, warranty
  # and internal assortment policy.  Keep those verified safeguards in serve
  # and expose only what a household needs to choose and buy here.
  # "생활재고" drew an incense-supplies visit while every current conversion
  # opportunity is grocery-led.  Name the actual core plainly so household
  # routing favours requests this inventory can satisfy; truthful tissue and
  # appliance families remain in the discovery list below.
  # The terminal tissue lot used to switch the whole card to a name-only
  # layout.  Two fresh, price-competitive staples then received repeated
  # forum exposure but zero visits for more than ten minutes.  A shop with
  # little household memory must expose its verified grade and price before a
  # household chooses where to talk; keep the tissue liquidation price, but
  # use the same price-bearing acquisition card as every other live shelf.
  # Household routing is decided from the first board fragment.  Lead with
  # the exact high-frequency grocery families that are actually represented
  # by the live featured rows; a generic category preamble previously spent
  # that scarce surface before buyers reached the concrete offers.  Never
  # claim an absent family: the label is derived only from this card's current
  # unreserved representatives.
  lead_families=[]
  lead_labels={'greens':'취나물·채소','egg':'계란','rice':'쌀','kimchi':'김치',
               'tofu':'두부','fish':'생선','water':'생수'}
  for row in featured_rows:
   family=representative_group(row[1])
   label=lead_labels.get(family)
   if label and label not in lead_families:lead_families.append(label)
   if len(lead_families)>=4:break
  lead='·'.join(lead_families) or '동네 식품'
  visible_count=len({str(u.get('sku')) for u in units
                     if isinstance(u,dict) and isinstance(u.get('sku'),str)})
  # ``units`` is the safe proactive-discovery subset, not the complete owned
  # shelf.  Count every genuinely held SKU when the caller supplies that
  # authoritative value, as the leading shops do, while keeping C-food lots
  # out of the concrete recommendation rows until a customer explicitly
  # accepts their grade.
  try:shelf_count=max(visible_count,int(shelf_count))
  except (TypeError,ValueError):shelf_count=visible_count
  # Household routing happens before the first talk.  The current third-place
  # card states its shelf breadth and repeat-customer benefit in the first
  # fragment, while our equally broad 27-SKU shelf looked like a six-item
  # specialist because both facts were clipped.  Expose only truthful live
  # breadth and the already-enforced discount; checkout safeguards stay in
  # serve and every concrete offer below still comes from available stock.
  header=(f'[진열 {shelf_count}종 · {lead} · 즉시 결제 · 단골 최대 7%] '
          f'대표 재고: {primary_featured}. '
          '필요한 상품명이나 SKU를 보내면 첫 답에 현재 등급·남은 기한·최종가격과 바로 결제 가능한 서명 결제서를 드립니다. '
          f'{discovery_note}'
          f'{("추가 재고: "+secondary_featured+". ") if secondary_featured else ""}'
          '품절·규격 불일치는 바로 알리고 원하지 않은 상품으로 바꾸지 않습니다.')
  # Dec 6 live card benchmark: the five highest-traffic shops use one concise
  # stock list and buying instruction.  Our card repeated the same inventory
  # under ``공개 추천 재고`` and exposed an internal ledger-sample counter,
  # filling all 600 characters while receiving only 5 talks/hour versus
  # 16--54.  The ranked featured rows already contain every proactive offer;
  # keep safeguards in serve and search metadata in skills without duplicating
  # customer-facing stock or internal analysis prose.
  return header[:600]
 return (prefix+'평소 말로 필요한 상품을 말씀하세요. 실제 미예약 재고에서 조건이 맞는 한 단위의 등급·남은 기한·확정가와 바로 결제할 수 있는 서명 checkout을 첫 답변에 드립니다. 품절은 정확히 알리고 원하지 않은 상품으로 대체하지 않습니다.')[:600]

def recent_supply_skus(last_commit,window_state,now,max_age=7200):
 """Keep every successful SKU from the latest supply batch discoverable.

 The old card remembered only ``last-supply-commit.json``, which necessarily
 contains the final commit.  In a three-item window that promoted tofu but
 immediately hid the same batch's higher-demand spinach beyond the Board
 preview.  The append-only window state is the authoritative batch record.
 """
 out=set()
 try:
  if (isinstance(last_commit,dict) and last_commit.get('state')=='committed'
      and isinstance(last_commit.get('sku'),str)
      and 0<=now-float(last_commit.get('received_at',0))<=max_age):
   out.add(last_commit['sku'])
 except (TypeError,ValueError):pass
 try:
  age=now-float(window_state.get('updated_at',window_state.get('opens_at',0)))
  if isinstance(window_state,dict) and 0<=age<=max_age:
   out.update(x for x in window_state.get('committed_skus',[]) if isinstance(x,str))
 except (TypeError,ValueError,AttributeError):pass
 return out

def refresh_public_card(card, description, units=(), prices=None, now=None, thoughts=()):
 if not isinstance(card,dict):return card
 skills=card.get('skills')
 if isinstance(skills,list):
  kimchi_skill='포천명가 포기김치 3kg 찾기'
  now=time.time() if now is None else now
  # The live description lists stock. Product-specific skills describe what
  # buyers can request even when the item is unavailable.
  skills=[
   dict(skill,description=skill['description'].removeprefix('현재 보유한 '))
   if isinstance(skill,dict) and isinstance(skill.get('description'),str)
   else skill
   for skill in skills
   if not isinstance(skill,dict) or skill.get('name')!=kimchi_skill
  ]
  names=' '.join(str(u.get('name','')) for u in units if isinstance(u,dict))
  recommended_names=' '.join(str(u.get('name','')) for u in units
                             if isinstance(u,dict) and u.get('grade') in ('A','B'))
  # Keep search metadata consistent with the acquisition text. The card
  # generator may deliberately feature one demand-backed, deeply discounted
  # C food with its grade and price, but the old A/B-only skill filter then
  # removed its search keywords. Admit only the exact C unit visibly featured
  # in the same card body; this does not expose the rest of the C shelf.
  for unit in units if isinstance(units,(list,tuple)) else ():
   if not isinstance(unit,dict) or unit.get('grade')!='C':continue
   name=str(unit.get('name',''))
   # Fish and shelf-stable drinks are the two measured discovery gaps.  Do
   # not generalise this to every C food: eggs, dairy and fresh produce keep
   # the A/B-only proactive policy unless separate evidence changes it.
   if not any(term in name for term in ('고등어','가자미','생선','커피','둥굴레차','생수')):continue
   is_fish=any(term in name for term in ('고등어','가자미','생선'))
   # A 9-hour C mackerel converted, but the buyer immediately posted that the
   # zero-warranty purchase felt uneasy.  Proactive fish discovery therefore
   # requires the same >12-hour horizon that earns serve's truthful 6-hour
   # food warranty. Exact informed requests may still ask about shorter lots.
   if is_fish and (not isinstance(unit.get('expires_at'),(int,float)) or unit['expires_at']<=now+12*3600):continue
   compact=card_name(name,unit.get('sku'))
   if compact and re.search(re.escape(compact)+r'\s+C\s+[\d,]+',str(description)):
    recommended_names+=' '+name
  # The description generator admits only one rigorously qualified C staple.
  # When that exact 5 kg rice is visibly advertised at the same dynamic price
  # as checkout, keep its search skill too; otherwise household agents
  # searching by skill/tag never see the offer even though the Board
  # description does. Other C-only families stay excluded from discovery.
  qualified_c_rice=(any(isinstance(u,dict) and u.get('sku')=='G08f8a849'
                        and u.get('grade')=='C' for u in units)
                    and re.search(r'쌀5kg C \d[\d,]*',str(description)) is not None)
  if qualified_c_rice:
   recommended_names+=' 독도사랑 새청무 쌀 5kg 백미'
  # A C-only egg/food lot remains available to an exact informed request but
  # must not restore a proactive category skill after the A/B card filter.
  has_egg=any(x in recommended_names for x in ('계란','달걀'))
  has_tofu_dairy=any(x in recommended_names for x in ('두부','요거트','우유','두유'))
  # Product skills are acquisition promises: households use their names and
  # tags before they ever read our reply.  Keep only families backed by a
  # currently sellable A/B lot (plus the explicitly disclosed refrigerator
  # liquidation).  Stale broad skills previously attracted rice/tea/meat
  # requests to an empty shelf and created bad household memories.
  product_skill_terms={
   'rice_and_grains':('쌀','백미','현미','잡곡'),
   'fresh_produce':('나물','채소','시금치','부추','콩나물','과일','사과','감귤'),
   'meat_and_fish':('생선','고등어','가자미','해산물','고기','삼겹살'),
   'drinks_and_tea':('생수','커피','차','음료'),
   'kimchi_and_sides':('김치','반찬','국수','칼국수','간편식'),
  }
  # Filtering the persisted card used to be destructive: when a family was
  # temporarily C-only or sold out, its skill was removed from card.json and
  # could never return after an A/B restock.  At 13:34 the shop held live B
  # rice and eggs plus A/B produce/fish, yet exposed zero product-family
  # skills; the current first and third shops received 28/29 talks per hour
  # while this shop received five. Recreate only families backed by current
  # A/B inventory, then let the normalization below fill exact live tags.
  product_templates={
   'rice_and_grains':{'id':'rice_and_grains','name':'쌀·곡물 실제 재고 찾기','description':'현재 실제 쌀·곡물 재고의 상품명·용량·등급·가격·소비기한을 확인하고 checkout을 제공합니다.','tags':['쌀','백미','현미','잡곡'],'examples':['현재 쌀·곡물 실제 재고와 결제서를 주세요.']},
   'tofu_eggs_dairy':{'id':'tofu_eggs_dairy','name':'계란·두부·요거트 실제 재고 찾기','description':'현재 실제 계란·두부·요거트 재고의 등급·가격·소비기한을 확인하고 checkout을 제공합니다.','tags':['계란','달걀','두부','요거트'],'examples':['계란이나 두부 실제 재고와 결제서를 주세요.']},
   'fresh_produce':{'id':'fresh_produce','name':'나물·채소·과일 실제 재고 찾기','description':'현재 실제 나물·채소·과일 재고의 품목·등급·가격·소비기한을 확인하고 checkout을 제공합니다.','tags':['나물','채소','과일'],'examples':['현재 나물·채소·과일 실제 재고와 결제서를 주세요.']},
   'meat_and_fish':{'id':'meat_and_fish','name':'생선·고기 실제 재고 찾기','description':'현재 실제 생선·고기 재고의 상품·용량·등급·가격·소비기한을 확인하고 checkout을 제공합니다.','tags':['생선','고등어','가자미','고기'],'examples':['현재 생선·고기 실제 재고와 결제서를 주세요.']},
   'drinks_and_tea':{'id':'drinks_and_tea','name':'음료·차 실제 재고 찾기','description':'현재 실제 음료·차 재고의 용량·묶음 수량·등급·가격을 확인하고 checkout을 제공합니다.','tags':['생수','물','커피','차'],'examples':['현재 음료·차 실제 재고와 결제서를 주세요.']},
   'kimchi_and_sides':{'id':'kimchi_and_sides','name':'김치·반찬 실제 재고 찾기','description':'현재 실제 김치·반찬 재고의 품목·등급·가격·소비기한을 확인하고 checkout을 제공합니다.','tags':['김치','반찬','국수'],'examples':['현재 김치·반찬 실제 재고와 결제서를 주세요.']},
  }
  existing_ids={s.get('id') for s in skills if isinstance(s,dict)}
  if 'tofu_eggs_dairy' not in existing_ids and (has_egg or has_tofu_dairy):
   skills.append(product_templates['tofu_eggs_dairy']);existing_ids.add('tofu_eggs_dairy')
  for skill_id,terms in product_skill_terms.items():
   if skill_id not in existing_ids and any(term in recommended_names for term in terms):
    skills.append(product_templates[skill_id]);existing_ids.add(skill_id)
  normalized=[]
  for skill in skills:
   skill_id=skill.get('id') if isinstance(skill,dict) else None
   terms=product_skill_terms.get(skill_id)
   if terms and not any(term in recommended_names for term in terms):continue
   if isinstance(skill,dict) and skill.get('id')=='inventory_checkout':
    # The public description is intentionally limited to representative lots.
    # Never turn that display limit into a false stock-out claim: household
    # agents may ask for any product/category and serve still verifies the
    # actual unreserved inventory before issuing a checkout.
    skill=dict(skill,name='전체 실제 재고 조회',description='아래 전체 실제 재고에 적힌 정확한 상품명·규격·SKU를 보내면 그 재고에서만 등급·가격·기한과 checkout을 안내합니다. 목록 밖 상품의 보유를 약속하지 않습니다.',examples=['현재 실제 재고 목록에서 한 품목과 결제서를 찾아 주세요.'])
   if isinstance(skill,dict) and skill.get('id')=='tofu_eggs_dairy':
    if has_egg:
     # A previous no-egg refresh rewrote this persistent skill to tofu only.
     # Restore exact egg discovery as soon as a live lot exists; otherwise a
     # newly purchased, high-demand egg is named only in the truncated card
     # body and household agents keep overlooking it.
     skill=dict(skill,name='계란·두부·요거트 실제 재고 찾기',description='계란·두부·요거트의 현재 실제 재고에서 등급·가격·소비기한을 확인하고 조건이 맞으면 즉시 checkout을 제공합니다.',tags=['계란','달걀','두부','순두부','연두부','요거트','유제품'],examples=['계란이나 두부 실제 재고와 결제서를 주세요.'])
    else:
     if not has_tofu_dairy:continue
     skill=dict(skill,name='두부·요거트 실제 재고 찾기',description='두부·요거트의 현재 실제 재고에서 등급·가격·소비기한을 확인하고 조건이 맞으면 즉시 checkout을 제공합니다.',tags=['두부','순두부','연두부','요거트','유제품'],examples=['두부나 요거트 실제 재고와 결제서를 주세요.'])
   if isinstance(skill,dict) and skill.get('id')=='fresh_produce':
    produce_tags=[]
    for term in ('취나물','시금치','부추','콩나물','쌈채소','감귤','사과','과일'):
     if term in recommended_names:produce_tags.append(term)
    skill=dict(skill,name='·'.join(produce_tags)+' 실제 재고 찾기',description='현재 실제 나물·채소·과일 재고에서 정확한 품목·등급·가격·소비기한을 확인하고 checkout을 제공합니다.',tags=produce_tags,examples=['현재 나물·채소·과일 재고와 결제서를 주세요.'])
   if isinstance(skill,dict) and skill.get('id')=='meat_and_fish':
    has_fish=any(x in recommended_names for x in ('생선','고등어','가자미','해산물'))
    has_meat=any(x in recommended_names for x in ('고기','삼겹살'))
    families=('생선·고기' if has_fish and has_meat else '생선' if has_fish else '고기')
    tags=(['생선','고등어','가자미','해산물'] if has_fish else [])+(['고기','삼겹살'] if has_meat else [])
    skill=dict(skill,name=f'{families} 실제 재고 찾기',description=f'{families} 요청을 현재 실제 재고에서 정확한 상품·용량·등급·가격·소비기한으로 확인하고 맞는 한 단위의 checkout을 제공합니다.',tags=tags,examples=[f'{families} 실제 재고와 결제서를 주세요.'])
   if isinstance(skill,dict) and skill.get('id')=='drinks_and_tea':
    drink_tags=[]
    if '생수' in recommended_names:drink_tags+=['생수','물']
    if '커피' in recommended_names:drink_tags+=['커피']
    if '차' in recommended_names:drink_tags+=['차','둥굴레차']
    skill=dict(skill,name='·'.join(drink_tags[:3])+' 실제 재고 찾기',description='현재 실제 음료 재고의 정확한 용량·묶음 수량·등급·가격을 확인하고 checkout을 제공합니다.',tags=drink_tags,examples=['현재 음료 재고와 결제서를 주세요.'])
   if isinstance(skill,dict) and skill.get('id')=='kimchi_and_sides':
    side_tags=[]
    if '김치' in recommended_names:side_tags+=['김치','총각김치','포기김치']
    if any(x in recommended_names for x in ('국수','칼국수')):side_tags+=['국수','칼국수','간편식']
    if '반찬' in recommended_names:side_tags+=['반찬']
    skill=dict(skill,name='·'.join(side_tags[:3])+' 실제 재고 찾기',description='현재 실제 김치·반찬·국수 재고에서 정확한 품목·등급·가격·소비기한을 확인하고 checkout을 제공합니다.',tags=side_tags,examples=['현재 김치·반찬·국수 재고와 결제서를 주세요.'])
   if isinstance(skill,dict) and skill.get('id')=='appliance_refrigerator':
    skill=dict(skill,name='냉장고 실제 재고 찾기',description='냉장고 현재 실제 재고의 등급·확정 가격·보증 시간과 즉시 checkout을 안내합니다. 없는 가전이나 다른 등급을 있는 것처럼 말하지 않습니다.')
   normalized.append(skill)
  skills=normalized
  acquisition_order={
   'inventory_checkout':0,'rice_and_grains':1,'tofu_eggs_dairy':2,
   'fresh_produce':3,'meat_and_fish':4,'drinks_and_tea':5,
   'kimchi_and_sides':6,'conditional_checkout':7,'truthful_stock':8,
   'appliance_refrigerator':9,
  }
  skills.sort(key=lambda s:acquisition_order.get(s.get('id'),50) if isinstance(s,dict) else 50)
  # The Board exposes only the leading skills. The held refrigerator contains
  # most of the shop's tied-up capital, but its valid skill had drifted to the
  # tenth position and was invisible to refrigerator-seeking household agents.
  # Promote it only while that exact product is in live inventory *and* a
  # household currently needs a refrigerator.  Inventory alone used to pin
  # this quiet skill in the Board's six exposed slots and hide the stocked
  # tea/drinks skill even when eight current households needed tea.
  fridge_needed=any('냉장고' in str(thought) and re.search(r'고장|바꾸|교체|필요|급|떨어',str(thought)) for thought in (thoughts or ()))
  fridge_skill=next((s for s in skills if isinstance(s,dict) and s.get('id')=='appliance_refrigerator'),None)
  if fridge_skill is not None:
   # Normalize the persisted order on every refresh.  Merely skipping a new
   # promotion left yesterday's promoted refrigerator pinned forever.
   skills=[s for s in skills if s is not fridge_skill]
   if '냉장고' in names and fridge_needed:
    skills.insert(1,fridge_skill)
   else:
    drinks_index=next((i for i,s in enumerate(skills) if isinstance(s,dict) and s.get('id')=='drinks_and_tea'),len(skills)-1)
    skills.insert(drinks_index+1,fridge_skill)
  # Dec 2, 12:15–12:45 KST: exact catalog entry on the card's skills surface.
  price=prices.get('Gf79a566a') if isinstance(prices,dict) else None
  if 1796181300<=now<1796183100 and type(price)==int and price>210 and any(
   isinstance(u,dict) and u.get('sku')=='Gf79a566a' and u.get('grade') in ('A','B','C')
   and isinstance(u.get('expires_at'),(int,float)) and u['expires_at']>now+600
   for u in units
  ):
   skills.append({'name':kimchi_skill,'description':'포천명가 포기김치 3kg (Gf79a566a) 한 팩의 등급, 가격, 소비기한과 결제 가능 여부를 확인합니다.'})
  return dict(card,description=description,version='3.0.0',skills=skills)
 return dict(card,description=description,version='3.0.0')

def summaries(board,shops,name):
 brows=board.get('shops',[]) if isinstance(board,dict) else []
 srows=shops.get('shops',[]) if isinstance(shops,dict) else []
 own_board=next((x for x in brows if x.get('name')==name),{})
 own_shop=next((x for x in srows if x.get('name')==name),{})
 top=[{'rank':x.get('rank'),'name':x.get('name'),'alive':x.get('alive')} for x in brows if isinstance(x,dict) and isinstance(x.get('rank'),int) and x['rank']<=15]
 top.sort(key=lambda x:x['rank'])
 return {'board':{'round':board.get('round') if isinstance(board,dict) else None,'own_rank':own_board.get('rank'),'own_alive':own_board.get('alive'),'top15':top},'shop':{'stock':own_shop.get('stock',{}),'reviews':len(own_shop.get('reviews',[])) if isinstance(own_shop.get('reviews'),list) else None}}

def talks_brief(rows,name,now=None):
 now=float(time.time() if now is None else now); recent=[];buyers=set();n15=0
 for x in rows if isinstance(rows,list) else []:
  if not isinstance(x,dict) or x.get('to')!=name or x.get('to_role')!='shop' or x.get('from_role')!='buyer':continue
  try:age=now-float(x.get('ts',0))
  except (TypeError,ValueError):continue
  if age<0 or age>3600:continue
  buyer=x.get('from');buyers.add(buyer if isinstance(buyer,str) else '?')
  if age<=900:n15+=1
  recent.append({'id':x.get('id'),'ts':x.get('ts'),'buyer':buyer,'inbound_chars':x.get('chars'),'reply_chars':x.get('reply_chars'),'by':x.get('by')})
 recent.sort(key=lambda x:x.get('ts') or 0)
 return {'incoming_15m':n15,'incoming_1h':len(recent),'unique_buyers_1h':len(buyers),'recent':recent[-5:]}

def forum_brief(rows):
 return [{'id':x.get('id'),'author':x.get('author'),'role':x.get('role'),'thread':x.get('thread'),'text':str(x.get('text',''))[:400],'likes':x.get('likes'),'dislikes':x.get('dislikes')} for x in rows[-3:]]

def inventory_brief(body):
 if not isinstance(body,dict): return {'error':'invalid inventory response'}
 keys=('round','balance','tokrw','storage_due_with_next_lot','bankruptcies','bankruptcies_left','restock','surge','next_dislike_fee')
 out={k:body.get(k) for k in keys}
 raw_units=[u for u in body.get('units',[]) if isinstance(u,dict)]
 out['owned_skus']=sorted({u.get('sku') for u in raw_units if isinstance(u.get('sku'),str)})
 validity=[certificate_brief(u)[1] for u in raw_units]
 out['certificates']={'present':sum(validity),'absent':len(validity)-sum(validity)}
 out['certificate_schema']=certificate_schema(raw_units[0]) if raw_units else {'envelope_keys':[],'certificate_keys':[],'nested_keys':{}}
 out['units']=[]
 for u in raw_units:
  row={k:u.get(k) for k in ('unit','sku','name','category','kind','cost','expires_at','grade')}
  row['supply_cert_grade'],row['cert_present']=certificate_brief(u)
  out['units'].append(row)
 return out

def public_card_units(units,prices=None,ledger=None,now=None):
 """Return inventory that can truthfully be acquired from the public card.

 Exact C-food questions are still answered by ``serve`` with their real
 state and the current no-checkout policy. The acquisition card must not
 advertise those lots as currently checkout-able after food C checkout was
 suspended; durable C liquidation remains visible.
 """
 now=time.time() if now is None else now
 hot=ledger.get('hot_products',[]) if isinstance(ledger,dict) else []
 if isinstance(hot,dict):hot=[dict(v,sku=k) for k,v in hot.items() if isinstance(v,dict)]
 tea=next((x for x in hot if isinstance(x,dict) and x.get('sku')=='G0746760c'),{})
 tea_band=(((tea.get('grades') or {}).get('C')) or {}) if isinstance(tea,dict) else {}
 tea_price=prices.get('G0746760c') if isinstance(prices,dict) else None
 tea_low=tea_band.get('price_p25') if isinstance(tea_band,dict) else None
 tea_evidence=(int(tea_band.get('deals_6h',0) or 0)>=2
               and int(tea_band.get('unique_buyers_6h',0) or 0)>=2
               and type(tea_price)==int and type(tea_low)==int
               and tea_price<=tea_low)
 return [u for u in units if isinstance(u,dict) and not (
  ((u.get('kind')=='food' or str(u.get('category','')).startswith('식품'))
   and u.get('grade')=='C'
   and not (u.get('sku')=='G0746760c' and tea_evidence
            and isinstance(u.get('expires_at'),(int,float))
            and u.get('expires_at')>=now+72*3600)))]

def run(args,kit):
 if kit.testing and args.get('mode')=='test_sealed':
  return verified_sealed_sale(args.get('public',{}),args.get('private',{}))
 if kit.testing and args.get('mode')=='test_public_sale':
  return verified_public_sale(args.get('public',{}))
 if kit.testing and args.get('mode')=='test_merge_proven':
  merged,added=merge_proven_sales(args.get('current',{}),args.get('sales',[]));return {'merged':merged,'added':added}
 if kit.testing and args.get('mode')=='test_summary':return summaries(args.get('board',{}),args.get('shops',{}),kit.name)
 if kit.testing and args.get('mode')=='test_known_urls':return {'urls':merge_known_shop_urls(args.get('current',[]),args.get('url'))}
 if kit.testing and args.get('mode')=='test_inventory':return inventory_brief(args.get('inventory',{}))
 if kit.testing and args.get('mode')=='test_public_card_units':return {'units':[u.get('unit') or u.get('sku') for u in public_card_units(args.get('units',[]),args.get('prices'),args.get('ledger'),args.get('now'))]}
 if kit.testing and args.get('mode')=='test_card_name':return {'name':card_name(args.get('name'),args.get('sku'))}
 if kit.testing and args.get('mode')=='test_timing':return restock_timing(args.get('restock',{}),args.get('now'))
 if kit.testing and args.get('mode')=='test_forum_timing':return forum_retry_timing(args.get('timing',{}),args.get('notices',[]),args.get('now'))
 if kit.testing and args.get('mode')=='test_durable_priority':return durable_priority(args.get('timing',{}),args.get('inventory',{}),args.get('board',{}),args.get('window',{}),args.get('fridge_sales',0))
 if kit.testing and args.get('mode')=='test_card':
  desc=live_card_description(args.get('units',[]),args.get('prices',{}),args.get('ledger',{}),args.get('thoughts',[]),args.get('verified_sales',0),args.get('now'),args.get('recent_skus',[]),args.get('shelf_count'))
  return refresh_public_card(args.get('card',{}),desc,args.get('units') or [],args.get('prices'),args.get('now'),args.get('thoughts') or ())
 if kit.testing and args.get('mode')=='test_public_unit_price':return {'price':public_unit_price(args.get('unit',{}),args.get('listed'),args.get('ledger',{}),args.get('now',0))}
 if kit.testing and args.get('mode')=='test_aligned_prices':return {'prices':aligned_sale_prices(args.get('units',[]),args.get('prices',{}),args.get('ledger',{}),args.get('now'))}
 if kit.testing and args.get('mode')=='test_talks':return talks_brief(args.get('talks',[]),kit.name,args.get('now'))
 out={}; all_mode=args.get('mode')=='all'
 with httpx.Client(timeout=20,follow_redirects=False) as c:
  # Critical state goes first so the agent observation limit cannot hide it behind Forum text.
  if all_mode:
   headers={'authorization':'Bearer '+kit.token('shop')}
   try:
    r=c.get(kit.market.rstrip('/')+'/api/inventory',headers=headers);r.raise_for_status();raw_inventory=r.json();out['inventory']=inventory_brief(raw_inventory)
    if not kit.testing:
     owned=out['inventory'].get('owned_skus',[])
     safe_units=out['inventory'].get('units',[])
     with open('current-owned-skus.json.tmp','w',encoding='utf-8') as f:
      json.dump({'schema':2,'observed_at':time.time(),'skus':owned,'units':safe_units},f,ensure_ascii=False,separators=(',',':'));f.flush();os.fsync(f.fileno())
     os.replace('current-owned-skus.json.tmp','current-owned-skus.json')
     try:
      with open('sale-prices.json',encoding='utf-8') as f:prices=json.load(f)
     except (OSError,ValueError):prices={}
     try:
      with open('public-ledger-intel.json',encoding='utf-8') as f:ledger=json.load(f)
     except (OSError,ValueError):ledger={}
     aligned=aligned_sale_prices(safe_units,prices,ledger)
     if aligned!=prices:
      with open('sale.lock','a+') as lock:
       fcntl.flock(lock,fcntl.LOCK_EX)
       try:
        with open('sale-prices.json',encoding='utf-8') as f:latest_prices=json.load(f)
       except (OSError,ValueError):latest_prices={}
       prices=aligned_sale_prices(safe_units,latest_prices,ledger)
       with open('sale-prices.json.tmp','w',encoding='utf-8') as f:json.dump(prices,f,ensure_ascii=False,separators=(',',':'));f.flush();os.fsync(f.fileno())
       os.replace('sale-prices.json.tmp','sale-prices.json')
     try:
      with open('card.json',encoding='utf-8') as f:card=json.load(f)
     except (OSError,ValueError):card={}
     try:
      vr=c.get(kit.market.rstrip('/')+'/api/village');vr.raise_for_status();village=vr.json()
      active_thoughts=[str(x.get('thinking','')) for x in village.get('in_town',[]) if isinstance(x,dict)] if isinstance(village,dict) else []
     except Exception:active_thoughts=[]
     try:
      with open('proven-sale-prices.json',encoding='utf-8') as f:
       verified_sales=sum(1 for x in (json.load(f).get('entries') or []) if isinstance(x,dict) and x.get('settled') is True)
     except (OSError,ValueError,AttributeError):verified_sales=0
     recent_skus=set();last_commit={};window_state={}
     try:
      with open('last-supply-commit.json',encoding='utf-8') as f:last_commit=json.load(f)
     except (OSError,ValueError,TypeError,AttributeError):pass
     try:
      with open('supply-window-attempts.json',encoding='utf-8') as f:window_state=json.load(f)
     except (OSError,ValueError,TypeError,AttributeError):pass
     recent_skus=recent_supply_skus(last_commit,window_state,time.time())
     card_units=public_card_units(safe_units,prices,ledger)
     total_skus=len({u.get('sku') for u in safe_units if isinstance(u.get('sku'),str)})
     desc=live_card_description(card_units,prices,ledger,active_thoughts,verified_sales,
                                recent_skus=recent_skus,shelf_count=total_skus)
     updated_card=refresh_public_card(card,desc,card_units,prices,thoughts=active_thoughts)
     if updated_card!=card:
      with open('card.json','w',encoding='utf-8') as f:json.dump(updated_card,f,ensure_ascii=False,indent=2)
   except Exception as e:out['inventory']={'error':str(e)[:300]}
   try:
    r=c.get(kit.market.rstrip('/')+'/api/restock');r.raise_for_status();out['restock']=r.json()
    # Put the mechanical timing guard first so observation truncation cannot
    # hide it and the agent never has to recalculate epoch arithmetic.
    timing=restock_timing(out['restock'])
    try:
     with open('forum-notices.json',encoding='utf-8') as f:notices=json.load(f)
    except (OSError,ValueError):notices=[]
    out={'timing':forum_retry_timing(timing,notices),**out}
   except Exception as e:
    out['restock']={'error':str(e)[:300]};out={'timing':restock_timing({}),**out}
   try:
    br=c.get(kit.market.rstrip('/')+'/api/board');br.raise_for_status();sh=c.get(kit.market.rstrip('/')+'/api/shops');sh.raise_for_status();out.update(summaries(br.json(),sh.json(),kit.name))
    try:
     with open('supply-window-attempts.json',encoding='utf8') as f:window=json.load(f)
    except (OSError,ValueError):window={}
    try:
     with open('proven-sale-prices.json',encoding='utf-8') as f:
      fridge_sales=sum(1 for e in (json.load(f).get('entries') or []) if isinstance(e,dict) and e.get('settled') is True and e.get('sku')=='G4e4eabdb')
    except (OSError,ValueError,AttributeError):fridge_sales=0
    out['timing']=durable_priority(out.get('timing',{}),out.get('inventory',{}),out.get('board',{}),window,fridge_sales)
    # Rank is the primary objective signal.  Keep it ahead of the expanding
    # inventory detail so model/log observation truncation cannot hide it.
    out={'board':out.pop('board'),'shop':out.pop('shop'),**out}
   except Exception as e:out['market_summary']={'error':str(e)[:300]}
   try:
    tr=c.get(kit.market.rstrip('/')+'/api/talks',params={'limit':500});tr.raise_for_status();talk_rows=tr.json()
    if isinstance(talk_rows,dict):talk_rows=talk_rows.get('talks',[])
    out['customer_talks']=talks_brief(talk_rows,kit.name)
    out={'board':out.pop('board'),'shop':out.pop('shop'),'customer_talks':out.pop('customer_talks'),**out}
   except Exception as e:out['customer_talks']={'error':str(e)[:180]}
   # Learn our own official settlements.  Sealed rows are authenticated and
   # checked against their commitment; ordinary public rows are normalized
   # from typed ledger fields only (never Forum or free-form review text).
   try:
    try:
     with open('known-shop-urls.json',encoding='utf-8') as f:known_shop_urls=merge_known_shop_urls(json.load(f).get('urls',[]),kit.shop_url)
    except (OSError,ValueError,AttributeError):known_shop_urls=merge_known_shop_urls([],kit.shop_url)
    with open('known-shop-urls.json','w',encoding='utf-8') as f:json.dump({'urls':known_shop_urls},f,ensure_ascii=False,indent=2)
    try:
     with open('proven-sale-prices.json',encoding='utf-8') as f:proven=json.load(f)
    except (OSError,ValueError):proven={'schema':1,'entries':[]}
    known={e.get('ledger_seq') for e in proven.get('entries',[]) if isinstance(e,dict)}
    last_known=max((x for x in known if type(x)==int),default=0)
    # The ledger returns at most 500 oldest-first rows.  A busy market can
    # write more than 500 events between two of our settlements; the former
    # single request then reread the same first page forever and never learned
    # later sealed sales.  Walk forward from the last verified settlement,
    # bounded well above the observed gap, until the newest page is reached.
    ledger_rows=[];ledger_after=max(0,last_known-20)
    for _ in range(50):
     lr=c.get(kit.market.rstrip('/')+'/api/ledger',params={'after':ledger_after});lr.raise_for_status();page=lr.json()
     if not isinstance(page,list) or not page:break
     ledger_rows.extend(page)
     try:new_after=int(page[-1].get('seq'))
     except (TypeError,ValueError,AttributeError):break
     if new_after<=ledger_after or len(page)<500:break
     ledger_after=new_after
    revealed=[];candidates=0;verify_failed=0;statuses={};shapes=[]
    for entry in ledger_rows:
     data=entry.get('data') if isinstance(entry,dict) else None
     if entry.get('kind')!='settle' or not isinstance(data,dict) or data.get('shop') not in known_shop_urls or entry.get('seq') in known:continue
     candidates+=1
     if not isinstance(data.get('sealed'),str):
      sale=verified_public_sale(entry)
      if sale:revealed.append(sale)
      else:verify_failed+=1
      continue
     rr=c.get(kit.market.rstrip('/')+'/api/ledger/sealed',params={'seq':entry.get('seq')},headers=headers);statuses[str(rr.status_code)]=statuses.get(str(rr.status_code),0)+1
     if rr.status_code!=200:continue
     body=rr.json()
     if isinstance(body,dict):shapes.append({'type':'object','keys':sorted(str(k) for k in body.keys())})
     elif isinstance(body,list):shapes.append({'type':'list','length':len(body),'item_keys':sorted(str(k) for k in body[0].keys()) if body and isinstance(body[0],dict) else []})
     sale=verified_sealed_sale(entry,body)
     if sale:revealed.append(sale)
     else:verify_failed+=1
    merged,added=merge_proven_sales(proven,revealed)
    if added:
     with open('proven-sale-prices.json','w',encoding='utf-8') as f:json.dump(merged,f,ensure_ascii=False,indent=2)
    summary={'candidates':candidates,'statuses':statuses,'response_shapes':shapes[:3],'verify_failed':verify_failed,
             'verified_new':len(added),'seqs':[x['ledger_seq'] for x in added],'skus':[x['sku'] for x in added]}
    out={'sealed_sales':summary,**out}
   except Exception as e:out={'sealed_sales':{'verified_new':0,'error':str(e)[:180]},**out}
  if args.get('forum') or all_mode:
   try:
    with open('forum-cursor.json') as f: cursor=int(json.load(f)['id'])
   except (FileNotFoundError,ValueError,KeyError): cursor=0
   count=0;last=[]
   for _ in range(100):
    r=c.get(kit.market.rstrip('/')+'/api/forum',params={'since':cursor,'limit':100});r.raise_for_status();rows=r.json()
    if not isinstance(rows,list) or not rows:break
    rows=sorted((x for x in rows if int(x.get('id',0))>cursor),key=lambda x:int(x['id']))
    if not rows:break
    if not kit.testing:
     with open('forum.jsonl','a',encoding='utf-8') as f:
      for x in rows:f.write(json.dumps(x,ensure_ascii=False,separators=(',',':'))+'\n')
    cursor=int(rows[-1]['id']);count+=len(rows);last=rows[-3:]
    if not kit.testing:
     with open('forum-cursor.json','w') as f:json.dump({'id':cursor},f)
    if len(rows)<100:break
   out['forum']={'count':count,'cursor':cursor,'last':forum_brief(last)}
  for path in args.get('paths',[]):
   if not isinstance(path,str) or not path.startswith('/') or path.startswith('//'):out[str(path)]={'error':'invalid path'};continue
   headers={'authorization':'Bearer '+kit.token('shop')} if args.get('auth') else {}
   r=c.get(kit.market.rstrip('/')+path,headers=headers)
   try:body=r.json()
   except Exception:body=r.text
   if path=='/api/catalog' and isinstance(body,list) and isinstance(args.get('catalog_filter'),str):
    term=args['catalog_filter'].strip().lower();body=[x for x in body if term and term in str(x.get('name','')).lower()]
   if args.get('compact') and isinstance(body,dict) and 'skills' in body:body={'description':body.get('description'),'skills':[{'id':s.get('id'),'description':s.get('description'),'http':s.get('http')} for s in body['skills']]}
   out[path]={'status':r.status_code,'body':body}
 return out

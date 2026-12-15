import httpx,json,time,hashlib,os,fcntl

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
 else:safe=max(15,min(300,opens_in-20))
 if is_open:
  next_action='supply_now';instruction='do not post or sleep; process supply candidates now'
 elif opens_in is not None and opens_in<=180:
  next_action='preserve_for_supply';instruction='preserve the forum slot; sleep exactly safe_sleep_seconds'
 else:
  next_action='announce_before_sleep';instruction='call announce_stock mode=reply before sleeping; then sleep exactly safe_sleep_seconds'
 return {'server_epoch':now,'open':is_open,'opens_at':opens_at,'closes_at':closes_at,
         'opens_in_seconds':opens_in,'safe_sleep_seconds':safe,
         'next_action':next_action,'instruction':instruction}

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
 labels=('계란','취나물','감귤','사과','고등어','쌀','둥굴레차','삼겹살','총각김치','연두부','두부','그릭요거트','시금치','쌈채소','생수','두유','우유','콩나물','가자미','김치','과자','스파게티','커피','식빵','현미','백미','부추')
 label=next((x for x in labels if x in text),None)
 m=__import__('re').search(r'\d+(?:\.\d+)?\s*(?:kg|g|ml|l|구|팩)',text,__import__('re').I)
 return (label+(m.group(0).replace(' ','') if m else '')) if label else text[:14].rstrip()

def active_need_count(unit,thoughts):
 text=(str(unit.get('name',''))+' '+str(unit.get('category',''))).lower()
 mapping=(
  (('쌀','백미','현미','잡곡'),('쌀','백미','현미','잡곡')),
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
  (('냉장고','냉동고'),('냉장고','냉동고')),
 )
 needs=[]
 for item_terms,need_terms in mapping:
  if any(x in text for x in item_terms):needs.extend(need_terms)
 if not needs:return 0
 negative=r'(?:필요\s*없|살\s*필요\s*없|사지\s*않|안\s*(?:사|살)|이미\s*(?:있|샀)|있으니\s*살\s*필요\s*없)'
 def positive(thought):
  clauses=[x for x in __import__('re').split(r'[,.!?\n]+|지만|는데',str(thought)) if x]
  return any(any(term in clause for term in needs) and not __import__('re').search(negative,clause) for clause in clauses)
 return sum(1 for thought in thoughts if positive(thought))

def aligned_sale_prices(units,prices,ledger):
 """Align the currently preferred grade to a proven price without a loss."""
 out=dict(prices) if isinstance(prices,dict) else {}
 hot=ledger.get('hot_products',[]) if isinstance(ledger,dict) else []
 if isinstance(hot,dict):hot=[dict(v,sku=k) for k,v in hot.items() if isinstance(v,dict)]
 products={p.get('sku'):p for p in hot if isinstance(p,dict) and isinstance(p.get('sku'),str)}
 rank={'A':3,'B':2,'C':1};best={}
 for u in units if isinstance(units,list) else []:
  if not isinstance(u,dict) or u.get('grade') not in rank or not isinstance(u.get('sku'),str):continue
  exp=u.get('expires_at');key=(rank[u['grade']],float(exp) if isinstance(exp,(int,float)) else float('inf'))
  if u['sku'] not in best or key>best[u['sku']][0]:best[u['sku']]=(key,u)
 for sku,(_,u) in best.items():
  band=((products.get(sku,{}) .get('grades') or {}).get(u.get('grade')) or {})
  try:p25=int(band.get('price_p25'));median=int(band.get('price_median',p25));deals=int(band.get('deals_6h',0));cost=int(u.get('cost'))
  except (TypeError,ValueError):continue
  current=out.get(sku)
  # The live A-fridge experiment deliberately undercuts a stale A band after
  # the only fresh buyer converted at 410,900 and the 558,140 band recorded no
  # sale for six hours.  Preserve that lower price while it remains profitable
  # instead of mechanically raising it back to the stale p25 on every observe.
  if sku=='G4e4eabdb' and type(current)==int and current<p25 and current-current//100-210>=cost:
   continue
  # Preserve a deliberate profitable undercut after a real checkout was
  # abandoned. Otherwise the next observation raises the experiment back to
  # p25 before another household can see it.
  if type(current)==int and current<p25 and current-current//100-210>=cost:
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
 return out

def public_unit_price(unit,listed,ledger,now):
 """Mirror serve's final-12-hour same-grade price on the public card."""
 if not isinstance(unit,dict) or type(listed)!=int or listed<=210:return listed
 expiry=unit.get('expires_at');sku=unit.get('sku');grade=unit.get('grade')
 if not isinstance(expiry,(int,float)) or not now+600<expiry<=now+43200:return listed
 hot=ledger.get('hot_products',[]) if isinstance(ledger,dict) else []
 if isinstance(hot,dict):hot=[dict(v,sku=k) for k,v in hot.items() if isinstance(v,dict)]
 product=next((p for p in hot if isinstance(p,dict) and p.get('sku')==sku),None)
 band=((product.get('grades') or {}).get(grade) if isinstance(product,dict) else None)
 try:p25=int(band.get('price_p25'))
 except (TypeError,ValueError,AttributeError):return listed
 return min(listed,p25) if p25>210 else listed

def live_card_description(units,prices,ledger,thoughts=(),verified_sales=0):
 hot=ledger.get('hot_products',[]) if isinstance(ledger,dict) else []
 if isinstance(hot,dict):hot=[dict(v,sku=k) for k,v in hot.items() if isinstance(v,dict)]
 products={x.get('sku'):x for x in hot if isinstance(x,dict) and isinstance(x.get('sku'),str)}
 demand={x.get('sku'):(int(x.get('deals_1h',0)),int(x.get('deals_6h',0))) for x in hot if isinstance(x,dict)}
 rows=[];seen=set();now=time.time();value_count=0
 # A SKU can have several lots.  The seller offers the highest available
 # grade first, so the public card must describe that same lot rather than
 # whichever unit happened to appear first in the inventory response.
 grade_rank={'A':3,'B':2,'C':1}
 ordered=sorted((u for u in units if isinstance(u,dict)),key=lambda u:grade_rank.get(u.get('grade'),0),reverse=True) if isinstance(units,list) else []
 for u in ordered:
  if not isinstance(u,dict):continue
  sku=u.get('sku');price=prices.get(sku) if isinstance(prices,dict) else None
  if not isinstance(sku,str) or sku in seen or type(price)!=int or u.get('grade') not in ('A','B','C'):continue
  expiry=u.get('expires_at')
  if isinstance(expiry,(int,float)) and expiry<=now+600:continue
  price=public_unit_price(u,price,ledger,now)
  name=card_name(u.get('name'),sku)
  env=u.get('cert',{});body=env.get('cert',{}) if isinstance(env,dict) else {};supplied=body.get('supplied_at') if isinstance(body,dict) else None
  try:recent=1 if 0<=time.time()-float(supplied)<=7200 else 0
  except (TypeError,ValueError):recent=0
  warranty=' 72h보증' if sku=='G4e4eabdb' and u.get('grade')=='A' else ''
  market_demand=demand.get(sku,(0,0))
  active=active_need_count(u,thoughts)
  band=((products.get(sku,{}).get('grades') or {}).get(u.get('grade')) if isinstance(products.get(sku,{}),dict) else None)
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
  quality=1 if u.get('grade') in ('A','B') else 0
  # Discovery must follow current household and settlement demand.  The old
  # quality-first ordering hid the market's busiest held staples beyond the
  # public card's 600-character limit simply because their random lot grade
  # was C.  Grade remains plainly disclosed and still breaks ties after live
  # demand; no price, checkout, or procurement safety gate is weakened.
  rows.append(((discoverable,1 if active>0 else 0,active)+market_demand+(quality,recent),f"{name} {u['grade']} {price:,}{warranty}"));seen.add(sku)
 rows.sort(key=lambda x:x[0],reverse=True)
 visible=rows[:12]
 # During rank recovery the single durable lot contains most of the cash tied
 # up in inventory.  Keep it out of the lead position when there is no live
 # appliance demand, but do not let twelve inexpensive staples hide it from
 # the public card entirely.  Replacing only the last visible row preserves
 # the proven food-first acquisition path while making the high-impact sale
 # discoverable to a household whose refrigerator has failed.
 fridge=next((x for x in rows if '냉장고' in x[1]),None)
 if fridge is not None and fridge not in visible and visible:
  visible=visible[:11]+[fridge]
 lead=' · '.join(x[1] for x in visible)
 value=f' · 공개 원장 같은 등급 하위 25% 가격 이하 {value_count}종' if value_count else ''
 proof=f'공식 정산 검증 {int(verified_sales)}건 · ' if isinstance(verified_sales,int) and verified_sales>0 else ''
 prefix=f'{proof}현재 결제 가능한 {len(rows)}종{value}: {lead}. ' if lead else f'{proof}현재 판매 가능한 재고를 확인해 드립니다. '
 return (prefix+'평소 말로 필요한 상품을 말씀하세요. 실제 미예약 재고에서 조건이 맞는 한 단위의 등급·남은 기한·확정가와 바로 결제할 수 있는 서명 checkout을 첫 답변에 드립니다. 품절은 정확히 알리고 원하지 않은 상품으로 대체하지 않습니다.')[:600]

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

def run(args,kit):
 if kit.testing and args.get('mode')=='test_sealed':
  return verified_sealed_sale(args.get('public',{}),args.get('private',{}))
 if kit.testing and args.get('mode')=='test_merge_proven':
  merged,added=merge_proven_sales(args.get('current',{}),args.get('sales',[]));return {'merged':merged,'added':added}
 if kit.testing and args.get('mode')=='test_summary':return summaries(args.get('board',{}),args.get('shops',{}),kit.name)
 if kit.testing and args.get('mode')=='test_known_urls':return {'urls':merge_known_shop_urls(args.get('current',[]),args.get('url'))}
 if kit.testing and args.get('mode')=='test_inventory':return inventory_brief(args.get('inventory',{}))
 if kit.testing and args.get('mode')=='test_timing':return restock_timing(args.get('restock',{}),args.get('now'))
 if kit.testing and args.get('mode')=='test_durable_priority':return durable_priority(args.get('timing',{}),args.get('inventory',{}),args.get('board',{}),args.get('window',{}),args.get('fridge_sales',0))
 if kit.testing and args.get('mode')=='test_card':return {'description':live_card_description(args.get('units',[]),args.get('prices',{}),args.get('ledger',{}),args.get('thoughts',[]),args.get('verified_sales',0))}
 if kit.testing and args.get('mode')=='test_public_unit_price':return {'price':public_unit_price(args.get('unit',{}),args.get('listed'),args.get('ledger',{}),args.get('now',0))}
 if kit.testing and args.get('mode')=='test_aligned_prices':return {'prices':aligned_sale_prices(args.get('units',[]),args.get('prices',{}),args.get('ledger',{}))}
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
     desc=live_card_description(raw_inventory.get('units',[]),prices,ledger,active_thoughts,verified_sales)
     if isinstance(card,dict) and card.get('description')!=desc:
      card['description']=desc;card['version']='3.0.0'
      with open('card.json','w',encoding='utf-8') as f:json.dump(card,f,ensure_ascii=False,indent=2)
   except Exception as e:out['inventory']={'error':str(e)[:300]}
   try:
    r=c.get(kit.market.rstrip('/')+'/api/restock');r.raise_for_status();out['restock']=r.json()
    # Put the mechanical timing guard first so observation truncation cannot
    # hide it and the agent never has to recalculate epoch arithmetic.
    out={'timing':restock_timing(out['restock']),**out}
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
   # Patch 4.1: learn only our own sealed settlements through the official
   # authenticated reveal endpoint, and cryptographically verify each reveal
   # against the public ledger commitment before it affects restocking.
   try:
    lr=c.get(kit.market.rstrip('/')+'/api/ledger',params={'after':-500});lr.raise_for_status();ledger_rows=lr.json()
    if not isinstance(ledger_rows,list):ledger_rows=[]
    try:
     with open('known-shop-urls.json',encoding='utf-8') as f:known_shop_urls=merge_known_shop_urls(json.load(f).get('urls',[]),kit.shop_url)
    except (OSError,ValueError,AttributeError):known_shop_urls=merge_known_shop_urls([],kit.shop_url)
    with open('known-shop-urls.json','w',encoding='utf-8') as f:json.dump({'urls':known_shop_urls},f,ensure_ascii=False,indent=2)
    try:
     with open('proven-sale-prices.json',encoding='utf-8') as f:proven=json.load(f)
    except (OSError,ValueError):proven={'schema':1,'entries':[]}
    known={e.get('ledger_seq') for e in proven.get('entries',[]) if isinstance(e,dict)}
    revealed=[];candidates=0;verify_failed=0;statuses={};shapes=[]
    for entry in ledger_rows:
     data=entry.get('data') if isinstance(entry,dict) else None
     if entry.get('kind')!='settle' or not isinstance(data,dict) or data.get('shop') not in known_shop_urls or not isinstance(data.get('sealed'),str) or entry.get('seq') in known:continue
     candidates+=1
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

import json,re,time,statistics
from collections import Counter,defaultdict
from datetime import datetime
import httpx
CARD_PATHS={e:'/entities/'+e+'/.well-known/agent-card.json' for e in ('clearing','orders','wholesale','forum','board','bank','model')}
CARD_PATHS['directory']='/.well-known/agent-card.json'
CARD_ENTITIES={p:e for e,p in CARD_PATHS.items()}
FRESH=re.compile(r'계란|달걀|채소|야채|시금치|취나물|부추|깻잎|상추|대파|양파|당근|감자|오이|양배추|토마토|콩나물|버섯|과일|사과|감귤|바나나|딸기|오렌지|수박|수산|생선|가자미|고등어|갈치|오징어|김치|신선|fresh|seafood|vegetable|fruit|eggs?|kimchi',re.I)
TOFU=re.compile(r'두부|\btofu\b',re.I)
CHILLED=re.compile(r'냉장|냉동|\b(?:chilled|refrigerated|frozen)\b',re.I)
AMBIENT=re.compile(r'상온|실온|\b(?:ambient|room temperature|shelf[- ]stable)\b',re.I)
MEAT=re.compile(r'삼겹살|목살|돼지고기|소고기|쇠고기|닭고기|닭가슴살|오리고기|한우|정육|축산|\b(?:pork|beef|poultry|raw meat)\b',re.I)
DRY_NOODLE=re.compile(r'건면|건조면|\bdried noodles?\b',re.I)
RAW_NOODLE=re.compile(r'생\s*(?:칼국수|면|파스타|우동)|\bfresh\s+(?:pasta|noodles?)\b',re.I)
MILK=re.compile(r'우유|원유|\b(?:fresh|whole|skimmed|low[- ]fat) milk\b',re.I)
UHT=re.compile(r'멸균|\bUHT\b',re.I)
MILK_OTHER=re.compile(r'분유|우유\s*(?:분말|가루|맛|향)|밀크\s*티|\b(?:powdered milk|milk powder)\b',re.I)
YOGURT=re.compile(r'요거트|요구르트|요구르뜨|요구르|\byogh?urts?\b',re.I)
YOGURT_OTHER=re.compile(r'(?:요거트|요구르트)\s*(?:맛|향|분말|가루)|\byogh?urt[- ]flavou?red\b',re.I)
AMBIENT_TOFU_SKU='G5c96ee78'
KNOWN_FRESH_SKUS={'G35745411','G045659e8','G36ca7485'}
def rows(j,*keys):
 if isinstance(j,list):return j
 if not isinstance(j,dict):return []
 return next((j[x] for x in keys if isinstance(j.get(x),list)),[])
def size(x):return len(json.dumps(x,ensure_ascii=False))
def card_route(a):
 p=a.get('path','');mode=a.get('mode')
 if not isinstance(p,str):raise ValueError('invalid path')
 by_path=CARD_ENTITIES.get(p)
 if mode not in ('card','wholesale_card') and not (not mode and (by_path or ('entity' in a and not p))):return None
 entity=a.get('entity',by_path if p else 'wholesale')
 path=CARD_PATHS.get(entity) if isinstance(entity,str) else None
 if not path or (p and p!=path):raise ValueError('unknown card entity')
 return entity,path

def read_agent_card(a,route,get,out):
 entity,path=route
 skill=a.get('skill')
 if 'skill' in a and (not isinstance(skill,str) or not skill.strip() or len(skill)>160):raise ValueError('invalid skill id')
 j=get(path)
 if not isinstance(j,dict):raise ValueError('invalid agent card')
 if skill is not None:
  match=next((x for x in rows(j,'skills') if isinstance(x,dict) and x.get('id')==skill),None)
  if match is None:raise ValueError('unknown skill id')
  full={'ok':True,'entity':entity,'url':j.get('url'),'skill':match}
  if size(full)<=1750:return full
  brief={'id':skill,'name':str(match.get('name') or '')[:90],'description':str(match.get('description') or '')[:350]}
  full={'ok':True,'entity':entity,'url':str(j.get('url') or '')[:250],'skill':brief,'truncated':True}
  for field in ('method','path','url','inputModes','outputModes','inputSchema','outputSchema','examples','tags'):
   if field not in match:continue
   brief[field]=match[field]
   if size(full)>1750:brief.pop(field)
  while size(full)>1750 and brief['description']:brief['description']=brief['description'][:len(brief['description'])//2]
  return full
 full={'ok':True,'entity':entity,'card':j}
 if size(full)<=1750:return full
 skills=[{f:str(x.get(f) or '')[:160] for f in ('id','name','description')} for x in rows(j,'skills') if isinstance(x,dict)]
 fields={'entity':entity,'name':str(j.get('name') or '')[:100],'url':str(j.get('url') or '')[:250],'description':str(j.get('description') or '')[:450],'truncated':True}
 for f in ('protocolVersion','preferredTransport'):
  if isinstance(j.get(f),str) and len(j[f])<=50:fields[f]=j[f]
 interfaces=[]
 for x in rows(j,'additionalInterfaces','supportedInterfaces'):
  if not isinstance(x,dict) or not isinstance(x.get('url'),str) or len(x['url'])>250:continue
  interfaces.append({f:x[f] for f in ('url','transport','protocolBinding','protocolVersion') if isinstance(x.get(f),str) and (f=='url' or len(x[f])<=50)})
  if len(interfaces)==2:break
 if interfaces:
  fields['interfaces']=interfaces
  while size({'ok':True,**fields,'skills':[]})>1750 and fields['description']:fields['description']=fields['description'][:len(fields['description'])//2]
 if size({'ok':True,**fields,'skills':skills})<=1750:return out(**fields,skills=skills)
 previews=[];seen=set()
 for x in skills:
  if x['id'] and x['id'] not in seen:previews.append({'id':x['id']});seen.add(x['id'])
 result={'ok':True,**fields,'skills':previews}
 while size(result)>1750 and result['description']:result['description']=result['description'][:len(result['description'])//2]
 while size(result)>1750 and previews:previews.pop()
 details={x['id']:x for x in skills}
 for x in previews:
  for field in ('name','description'):
   if not details[x['id']][field]:continue
   x[field]=details[x['id']][field]
   if size(result)>1750:x.pop(field)
 if not previews:return out(**fields,skills=skills)
 return result

def fresh_item(x):
 name=str(x.get('name') or '')
 fields=' '.join(str(x.get(f) or '') for f in ('name','category','kind'))
 storage=' '.join(str(x.get(f) or '') for f in ('storage','storage_type','storage_condition','storage_conditions'))
 specific=name+' '+storage;sku=x.get('sku')
 if sku in KNOWN_FRESH_SKUS or CHILLED.search(specific):return True
 if TOFU.search(name) or sku==AMBIENT_TOFU_SKU:
  if AMBIENT.search(specific):return False
  if CHILLED.search(fields):return True
  if AMBIENT.search(fields):return False
  return sku!=AMBIENT_TOFU_SKU
 if MEAT.search(fields):
  if AMBIENT.search(specific):return False
  return True
 if (MILK.search(name) and not MILK_OTHER.search(name)) or (YOGURT.search(name) and not YOGURT_OTHER.search(name)):
  if CHILLED.search(fields):return True
  return not bool(AMBIENT.search(specific) or UHT.search(specific))
 if '칼국수' in name or sku=='G180066f2' or RAW_NOODLE.search(name):
  if CHILLED.search(fields):return True
  if AMBIENT.search(specific) or DRY_NOODLE.search(name):return False
  if sku=='G180066f2' or RAW_NOODLE.search(name):return True
 return bool(CHILLED.search(fields) or FRESH.search(fields))
def price_caps(group,sku,list_price):
 caps={};b=group.get((sku,'B'))
 for grade in ('A','B','C'):
  values=group.get((sku,grade))
  if values:cap=int(statistics.median(values)*97//100)
  elif grade=='C' and b:cap=int(statistics.median(b)*80//100)
  elif list_price is not None:cap=int(list_price*85//100)
  else:continue
  if cap>0:caps[grade]=cap
 return caps

def run(a,k):
 client=None;deadline=time.monotonic()+80
 def out(**x):
  d={'ok':True,**x}
  while size(d)>1750:
   lists=[v for v in d.values() if isinstance(v,list) and v]
   if not lists:return {'ok':False,'error':'oversize'}
   if d.get('truncated') and d.get('skills'):d['skills'].pop()
   else:max(lists,key=size).pop()
  return d
 def get(p,auth=False):
  nonlocal client
  is_card=p in CARD_ENTITIES
  if not is_card and (not re.fullmatch(r'/api/[a-zA-Z0-9_/?&=.%+\-]+',p) or '..' in p or p.split('?')[0]=='/api/join'):raise ValueError('invalid path')
  if k.testing:return a['fixture'][p]
  left=deadline-time.monotonic()
  if left<=0:raise ValueError('read deadline')
  if client is None:client=httpx.Client(follow_redirects=False)
  r=client.get(k.market.rstrip('/')+p,headers={'Authorization':'Bearer '+k.token('shop')} if auth and not is_card else {},timeout=min(6,left));r.raise_for_status();return r.json()
 def data(x):return x.get('data') or {}
 def ts(x):return float(x.get('ts',x.get('at',0)))
 def norm(s):return str(s or '').strip().rstrip('/').casefold()
 def own(x):
  ids={norm(k.shop_url),norm(k.name)}-{''}
  return any(norm(data(x).get(f)) in ids for f in ('shop','shop_url'))
 def live(x,now):
  if x.get('sold') or x.get('expired') or x.get('sold_at') or x.get('discarded_at') or norm(x.get('status')) in ('sold','expired','discarded'):return False
  end=x.get('expires_at')
  if end in (None,'',0):return True
  try:return float(end)>now
  except (ValueError,TypeError):
   try:
    d=datetime.fromisoformat(str(end).replace('Z','+00:00'))
    return d.tzinfo is None or d.timestamp()>now
   except (ValueError,OverflowError):return True
 try:
  mode=a.get('mode');now=float(a.get('now',time.time())) if k.testing else time.time()-155
  if a.get('method','GET')!='GET':raise ValueError('read only')
  route=card_route(a)
  if route:return read_agent_card(a,route,get,out)
  p=a.get('path','')
  if mode in ('inventory','inventory_units'):
   j=get('/api/inventory',True);u=rows(j,'units');selected=[{f:x[f] for f in ('sku','unit','name','grade','cost','expires_at') if f in x} for x in u if not a.get('sku') or x.get('sku')==a['sku']]
   return out(balance=j.get('balance') if isinstance(j,dict) else None,count=len(u),lines=len({x.get('sku') for x in u}),units=selected if mode=='inventory_units' else [])
  q=norm(a.get('query'));sku=a.get('sku')
  if mode=='top15':
   if sku is not None and (not isinstance(sku,str) or not sku.strip()):raise ValueError('invalid sku')
   try:offset=int(a.get('offset',0));limit=int(a.get('limit',5))
   except (TypeError,ValueError,OverflowError):raise ValueError('invalid page')
   if not 0<=offset<=15 or not 1<=limit<=15:raise ValueError('invalid page')
   missing_only=a.get('missing_only',False);buyable_only=a.get('buyable_only',False);window=a.get('window_h',12)
   if type(missing_only) is not bool:raise ValueError('missing_only must be boolean')
   if type(buyable_only) is not bool:raise ValueError('buyable_only must be boolean')
   if type(window) is not int or window not in (2,12,24):raise ValueError('window_h must be 2, 12 or 24')
  if not mode and p.split('?')[0]!='/api/catalog':
   j=get(p,a.get('auth') in (True,'shop'));r=rows(j,'units','items','entries','ledger','shops','agents','posts','data');return out(count=len(r),fields=list(j) if isinstance(j,dict) else [],summary={key:v for key,v in j.items() if v is None or isinstance(v,(bool,int,float))} if isinstance(j,dict) else {},rows=r[:10])
  if not mode or q or sku or mode=='top15':
   c=get('/api/catalog');products=rows(c,'items','catalog','products','skus');matches=[x for x in products if (not sku or x.get('sku')==sku) and (not q or q in norm(x.get('name')) or q==norm(x.get('category')))]
   if not mode:return out(count=len(matches),fields=list(c) if isinstance(c,dict) else [],products=matches[:10])
  if mode not in ('scan','review','top15'):raise ValueError('unknown mode')
  ledger={};cursor=-5000
  for _ in range(80):
   page=rows(get('/api/ledger?after='+str(cursor)),'entries','ledger')
   if not page:break
   nxt=max(int(x['seq']) for x in page)
   if nxt<=cursor:break
   ledger.update((int(x['seq']),x) for x in page);cursor=nxt
  else:raise ValueError('ledger page limit')
  day=[x for x in ledger.values() if x.get('kind')=='settle' and x.get('round',4)==4 and 0<=now-ts(x)<86400]
  ss=[x for x in day if now-ts(x)<43200];group=defaultdict(list)
  for x in ss:
   d=data(x);s=d.get('sku');g=d.get('grade');amount=d.get('amount')
   if s and g and type(amount) in (int,float) and 0<amount<float('inf'):group[s,g].append(amount)
  if mode=='top15':
   by_sku={x.get('sku'):x for x in products}
   held=Counter(x.get('sku') for x in rows(get('/api/inventory',True),'units') if live(x,now))
   sold=Counter(data(x)['sku'] for x in day if now-ts(x)<window*3600 and isinstance(data(x).get('sku'),str) and data(x)['sku'])
   own_sold=Counter(data(x)['sku'] for x in day if isinstance(data(x).get('sku'),str) and data(x)['sku'] and own(x))
   top=sorted(sold,key=lambda s:(-sold[s],s))[:15]
   fresh={s for s in top if s in by_sku and fresh_item(dict(by_sku[s],sku=s))}
   cap={s:max(0,own_sold[s]-held[s]) for s in fresh}
   room={};prices={};caps={}
   for s in top:
    ceiling=own_sold[s] if s in fresh else (2*own_sold[s] if own_sold[s]>0 else 3)
    room[s]=max(0,min(3,ceiling)-held[s]) if s in by_sku else 0
    price=by_sku.get(s,{}).get('list_price')
    prices[s]=price if type(price) in (int,float) and 0<price<float('inf') else None
    if (buyable_only or missing_only) and room[s]>0:caps[s]=price_caps(group,s,prices[s])
   ranked=[(i,s) for i,s in enumerate(top,1) if (sku is None or s==sku) and (not missing_only or not held[s]) and (not buyable_only or (room[s]>0 and caps.get(s)))];page=[]
   for i,s in ranked[offset:offset+limit]:
    x=by_sku.get(s,{})
    item={'rank':i,'sku':s,'name':str(x.get('name') or s)[:56],'kind':str(x.get('kind') or '')[:20],'category':str(x.get('category') or '')[:24],'settles':sold[s],'held':held[s],'median_b':statistics.median(group[s,'B']) if group.get((s,'B')) else None,'list_price':prices[s],'our_sold_24h':own_sold[s]}
    if s in fresh:item['fresh_cap']=cap[s]
    if buyable_only or missing_only:item['stock_room']=room[s]
    if buyable_only:
     qty=min(2,room[s]);item.update(item=s,qty=qty,suggested_qty=qty,price_caps=caps[s])
     item['max_unit_cost']={g:max(0,p-p//100-210) for g,p in caps[s].items()}
    if missing_only:
     if not room[s]:item['buy_block']='not_in_catalog' if s not in by_sku else ('fresh_day_cap' if s in fresh else 'stock_cap')
     elif not caps.get(s):item['buy_block']='no_price_basis'
    page.append(item)
   result={'ok':True,'window_h':window,'count':len(top),'held_types':sum(held[s]>0 for s in top),'offset':offset,'products':page}
   if missing_only:result['missing_count']=sum(held[s]==0 for s in top)
   if buyable_only:result['candidate_count']=len(ranked)
   while True:
    end=offset+len(page);result['next_offset']=end if end<len(ranked) else None
    if size(result)<=1750:return result
    if len(page)<=1:raise ValueError('oversize')
    page.pop()
  if q or sku:
   ret=[]
   for x in matches:
    s=x.get('sku');m={g:[statistics.median(v),len(v)] for (key,g),v in group.items() if key==s};ret.append({**{key:x[key] for key in ('sku','name','kind','list_price') if key in x},'grades':m})
   ret.sort(key=lambda x:-sum(v[1] for v in x['grades'].values()));return out(count=len(ret),products=ret[:12])
  h=[x for x in ss if now-ts(x)<7200];shops=rows(get('/api/shops'),'shops','agents');lookup={norm(x.get('url')):x.get('name') for x in shops};cn=Counter(lookup.get(norm(data(x).get('shop')),data(x).get('shop','?')) for x in h);posts=Counter(x.get('author') for x in rows(get('/api/forum'),'data','posts','items') if x.get('role')=='shop' and now-3600<=ts(x)<=now+10);w=[]
  for n,num in cn.most_common(3)+[(k.name,sum(own(x) for x in h))]:
   r=next((x for x in shops if x.get('name')==n),{});stock=r.get('stock') or {};stock=stock if isinstance(stock,dict) else {};w.append({'name':n,'settles_2h':num,'units':sum(v for v in stock.values() if type(v) in (int,float)),'lines':len(stock),'description':str(r.get('description') or '')[:40],'posts_1h':posts[n]})
  return out(m=sum(now-ts(x)<3600 for x in h),s=sum(own(x) and now-ts(x)<3600 for x in h),market_2h=len(h),own_2h=sum(own(x) for x in h),last_seq=cursor,winners=w)
 except Exception as e:return {'ok':False,'error':str(e)[:240]}
 finally:
  if client is not None:client.close()

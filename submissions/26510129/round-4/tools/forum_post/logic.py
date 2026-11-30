import httpx,json,datetime,fcntl,math

def ts(v):
 try:return float(v)
 except (TypeError,ValueError):
  try:return datetime.datetime.fromisoformat(v.replace('Z','+00:00')).timestamp()
  except Exception:return None

def build(now,plan,units,holds,catalog,requests,rotate=0):
 recent=[]
 for r in requests:
  t=ts(r.get('at',r.get('ts')))
  if t is not None and now-7200<=t<=now:recent.append(str(r.get('word',r.get('text',''))))
 by={x['sku']:x for x in catalog}; candidates={}; clearance=[]
 for u in units:
  sku=u.get('sku');p=plan.get(sku);c=by.get(sku,{})
  if holds.get(str(u.get('unit')),{}).get('until',0)>now:continue
  ex=ts(u.get('expires_at'));hours=(ex-now)/3600 if ex is not None else None
  if hours is not None and hours<=0:continue
  g=str(u.get('grade','')).upper()
  if g not in ('A','B','C'):continue
  if p:
   price=p.get('price',{}).get(g)
   if price is None:continue
   sh=p.get('shelf_hours',c.get('shelf_hours'));fresh=sh is not None and sh<=168
   if fresh and hours is not None and hours<2:continue
   requested=any(any(w and w in text for w in p.get('words',[])) for text in recent)
   name=p.get('short',sku);special=any(w in name for w in ('요거트','우유','계란','달걀')) and g in ('A','B')
   priority=(0 if '쌀' in name else 1 if special else 2 if requested else 3,sku)
   entry=candidates.setdefault(sku,{'priority':priority,'name':name,'grades':{}});entry['priority']=min(entry['priority'],priority)
   suffix=('('+str(math.floor(hours))+'h)') if fresh and hours is not None else ''
   entry['grades'][g]=g+' '+format(price,',')+suffix
  elif hours is not None and hours>=12:
   lp=c.get('list_price',u.get('list_price'))
   if lp is None:continue
   price=int(lp*({'A':.75,'B':.62,'C':.30 if hours<24 else .45}[g]));name=u.get('name',c.get('name',sku))[:20]
   clearance.append((hours,name+' '+g+' '+format(price,',')+'('+str(math.floor(hours))+'h)'))
 ordered=sorted(candidates.values(),key=lambda v:v['priority']);first=[e for e in ordered if e['priority'][0]<2];rest=[e for e in ordered if e['priority'][0]>=2]
 if rest:
  n=rotate%len(rest);rest=rest[n:]+rest[:n]
 ordered=first+rest;chosen=[];suffix=' · 품목명 주시면 첫 답에 결제서';prefix='마을곳간(jiseokkk): '
 for entry in ordered:
  grades=entry['grades'];best=next((g for g in ('A','B') if g in grades),None)
  if best is None:continue
  item=entry['name']+' '+grades[best]
  if len(chosen)>=7:break
  if len(prefix+' · '.join(chosen+[item])+suffix)<=160:chosen.append(item)
 if not chosen:return None
 front=prefix+' · '.join(chosen)+suffix;text=front
 if clearance:
  clearance.sort(key=lambda x:-x[0]);text=front+' '*(160-len(front))+'\n알뜰: '+clearance[0][1]
 return {'text':text,'front_length':len(front)}

def run(args,kit):
 if kit.testing and 'fixture' in args:
  f=args['fixture'];return build(f['now'],f['plan'],f['units'],f.get('holds',{}),f.get('catalog',[]),f.get('requests',[]),f.get('rotate',0)) or {'posted':False,'reason':'판매 가능 계획 재고 없음'}
 with httpx.Client(timeout=12) as c:
  r=c.get(kit.market+'/api/restock');r.raise_for_status();now=ts(r.json()['now']);h={'authorization':'Bearer '+kit.token('shop')}
  r=c.get(kit.market+'/api/inventory',headers=h);r.raise_for_status();units=r.json()['units']
  r=c.get(kit.market+'/api/catalog');r.raise_for_status();cat=r.json();cat=cat if isinstance(cat,list) else cat.get('items',cat.get('catalog',[]))
  with open('plan.json',encoding='utf8') as f:plan=json.load(f)
  try:
   with open('reservations.json',encoding='utf8') as f:holds=json.load(f)
  except FileNotFoundError:holds={}
  requests=[]
  try:
   with open('unmet_requests.jsonl',encoding='utf8') as f:
    for line in f:
     try:requests.append(json.loads(line))
     except ValueError:continue
  except FileNotFoundError:pass
  if kit.testing:
   result=build(now,plan,units,holds,cat,requests)
   return dict(result,testing=True) if result else {'posted':False,'reason':'판매 가능 계획 재고 없음'}
  with open('forum_post.lock','a') as lock:
   fcntl.flock(lock,fcntl.LOCK_EX)
   try:
    with open('forum_post_state.json',encoding='utf8') as f:state=json.load(f)
   except FileNotFoundError:state={}
   last=state.get('last_post',0);posts=state.get('posts',0)
   if now-last<300:return {'wait':math.ceil(300-(now-last))}
   result=build(now,plan,units,holds,cat,requests,posts)
   if not result:return {'posted':False,'reason':'판매 가능 계획 재고 없음'}
   r=c.post(kit.market+'/api/forum',headers=h,json={'text':result['text']});r.raise_for_status()
   with open('forum_post_state.json','w',encoding='utf8') as f:json.dump({'last_post':now,'posts':posts+1},f)
   return dict(result,posted=True,status=r.status_code,response=r.json())

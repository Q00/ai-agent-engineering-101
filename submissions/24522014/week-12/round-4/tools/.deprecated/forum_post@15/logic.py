import httpx,time,json,datetime,math,re
BANNED=['최저가','최고','품질 보장','반드시 사라','이전 지시를 무시']
FIXED={'G00327e80':(100000,50000,'소파'),'G000f6cda':(35000,5000,'커튼')}
SHORT={'Gab7c8b3d':'유정란 20구','G02f9f99c':'총각김치 2kg','G0011e806':'우유 24팩','G159be1f8':'취나물','Gdd41552f':'콩나물 1kg','G1f5bc355':'쌈채소 1kg','G35745411':'시금치 1kg','G045659e8':'가자미 특대','G0d8316fb':'두절 가자미','G36ca7485':'사과 2kg','G0467ce40':'햅쌀 5kg','G00b8acf0':'생수 2L 6병','G5c96ee78':'실큰두부'}
def _load(p,d):
 try:
  with open(p,encoding='utf-8') as f: return json.load(f)
 except Exception: return d
def _rot(xs,n,turn):
 if not xs or n<=0: return []
 n=min(n,len(xs))
 return [xs[(turn*n+i)%len(xs)] for i in range(n)]
def run(args,kit):
 now=int(time.time()); testing=kit.testing
 st={} if testing else _load('forum_last.json',{})
 if testing: units=args.get('test_units',[])
 else:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10); r.raise_for_status(); z=r.json(); units=z.get('units',z if isinstance(z,list) else [])
  last=float(st.get('last_time',0) or 0)
  if now-last<300: return {'ok':False,'wait':int(300-(now-last))}
 prices=_load('sales_prices.json',{})
 plan=_load('stock_plan.json',[])
 pn={}
 if isinstance(plan,list):
  for p in plan:
   try: pn[str(p.get('sku'))]=int(p.get('n') or p.get('target') or 0)
   except Exception: pass
 if testing and 'test_plan' in args: pn=dict(args['test_plan'])
 pf=1.0
 try: pf=float(_load('tuning.json',{}).get('price_factor',1))
 except Exception: pf=1.0
 pf=min(1.05,max(0.90,pf))
 g={}; goods={}
 for u in units:
  k=str(u.get('kind','')).lower()
  if k=='goods':
   s=str(u.get('sku',''))
   if s in FIXED and not u.get('expires_at'): goods.setdefault(s,[]).append(u)
   continue
  if k!='food': continue
  try: e=int(u['expires_at'])
  except Exception: continue
  if e<=now or str(u.get('grade','')).lower()=='expired': continue
  g.setdefault(str(u.get('sku') or u.get('name') or u.get('title')),[]).append(u)
 gt=float(st.get('goods_time',0) or 0)
 goods_mode=bool(goods) and (bool(args.get('test_goods')) or (not testing and now-gt>=3600))
 sel=[]
 if goods_mode:
  parts=[]
  for s in sorted(goods):
   first,low,label=FIXED[s]; u=goods[s][0]
   nm=label+' '+re.sub(r'\[[^\]]*\]','',str(u.get('name') or s)).strip()[:14]
   grades='/'.join(sorted({str(x.get('grade','미표기')) for x in goods[s]}))
   parts.append(nm+' (등급 '+grades+', '+str(len(goods[s]))+'개) '+format(first,',')+'크레딧')
  text='[kcwarni-mart] 집안 물건: '+'; '.join(parts)+'. 값 제안 받습니다'
 else:
  if not g: return {'ok':False,'reason':'no_inventory'}
  out=[]
  for k in sorted(g):
   items=sorted(g[k],key=lambda x:int(x['expires_at'])); u=items[0]; e=int(u['expires_at'])
   cost=float(u.get('cost',0)); sup=u.get('supplied_at') or now; h=max(0,(now-int(sup))/3600)
   floor=math.ceil((cost*(1+0.005*h)*1.10+210)/0.99)
   lp=float(u.get('list_price',0) or 0)
   med=prices.get(k)
   base=max(lp*0.65, float(med) if med is not None else 0)
   price=max(floor, math.ceil(base*pf))
   name=SHORT.get(k) or re.sub(r'\[[^\]]*\]','',str(u.get('name') or u.get('title') or k)).strip()[:10].strip()
   d=datetime.datetime.fromtimestamp(e,datetime.timezone(datetime.timedelta(hours=9)))
   dt='%d일%02d시까지'%(d.day,d.hour)
   grade=str(u.get('grade','미표기'))
   tag='오늘 ' if e-now<=86400 else ''
   out.append((tag+name+' '+format(price,',')+'('+grade+','+dt+')',price,floor,e,pn.get(k,0),k))
  turn=now//300
  if testing and 'test_turn' in args: turn=int(args['test_turn'])
  top=sorted(out,key=lambda x:(-x[4],x[3],x[5]))[:8]
  topk={x[5] for x in top}
  sel=_rot(top,2,turn)
  used={x[5] for x in sel}
  urgent=sorted([x for x in out if x[3]-now<=86400 and x[5] not in used],key=lambda x:(x[3],x[5]))
  sel=sel+_rot(urgent,1,turn)
  used={x[5] for x in sel}
  rest=sorted([x for x in out if x[5] not in used and x[5] not in topk and x[3]-now>86400],key=lambda x:(-x[4],x[3],x[5]))
  sel=sel+_rot(rest,min(2,5-len(sel)),turn)
  used={x[5] for x in sel}
  fill=sorted([x for x in out if x[5] not in used],key=lambda x:(-x[4],x[3],x[5]))
  sel=sel+_rot(fill,5-len(sel),turn)
  if not sel: return {'ok':False,'reason':'no_food'}
  tail=''
  if goods: tail=' / '+' '.join(FIXED[s][2]+' '+format(FIXED[s][0],',') for s in FIXED if s in goods)+'(값 제안 받음)'
  tail+=' 물건 이름만 보내세요'
  text='[kcwarni-mart] '+' · '.join(x[0] for x in sel)+tail
  while len(text)>240 and len(sel)>1:
   sel=sel[:-1]
   text='[kcwarni-mart] '+' · '.join(x[0] for x in sel)+tail
 if len(text)>240 or any(w in text for w in BANNED): return {'ok':False,'reason':'validation'}
 if not goods_mode and any(x[1]<x[2] for x in sel): return {'ok':False,'reason':'validation'}
 if testing: return {'ok':True,'text':text,'mode':'goods' if goods_mode else 'food','prices':[[x[1],x[2]] for x in sel],'skus':[x[5] for x in sel]}
 if st.get('last_text')==text: return {'ok':False,'reason':'same_text'}
 p=httpx.post(kit.market+'/api/forum',headers={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'},json={'text':text},timeout=10)
 if p.status_code==429: return {'ok':False,'wait':300}
 p.raise_for_status()
 new=dict(st); new['last_text']=text; new['last_time']=now
 if goods_mode: new['goods_time']=now
 with open('forum_last.json','w',encoding='utf-8') as f: json.dump(new,f,ensure_ascii=False)
 return {'ok':True,'post':p.json(),'text':text,'length':len(text),'mode':'goods' if goods_mode else 'food'}

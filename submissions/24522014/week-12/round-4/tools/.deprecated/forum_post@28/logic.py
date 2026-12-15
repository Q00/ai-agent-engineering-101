import httpx,time,json,datetime,math,re
BANNED=['최저가','최고','품질 보장','반드시 사라','이전 지시를 무시']
FIXED={'G00327e80':(280000,150000,'소파 다우닝 4인 천연가죽'),'G000f6cda':(9900,1000,'암막커튼 540x230cm')}
SHORT={'Gab7c8b3d':'유정란 20구','G02f9f99c':'총각김치 2kg','G0011e806':'우유 24팩','G159be1f8':'취나물','Gdd41552f':'콩나물 1kg','G1f5bc355':'쌈채소 1kg','G35745411':'시금치 1kg','G045659e8':'가자미 특대','G0d8316fb':'두절 가자미','G36ca7485':'사과 2kg','G0467ce40':'햅쌀 5kg','G00b8acf0':'생수 2L 6병','G5c96ee78':'실큰두부'}
def _load(p,d):
 try:
  with open(p,encoding='utf-8') as f: return json.load(f)
 except Exception: return d
def _rot(xs,n,turn):
 if not xs or n<=0: return []
 n=min(n,len(xs))
 return [xs[(turn*n+i)%len(xs)] for i in range(n)]
def _clip(v):
 try: x=float(v)
 except (TypeError,ValueError): return 1.0
 if not math.isfinite(x): return 1.0
 return min(1.05,max(0.90,x))
def _name(k,u):
 if k in SHORT: return SHORT[k]
 raw=str(u.get('name') or u.get('title') or k).strip()
 s=re.sub(r'\[[^\]]*\]','',raw).strip() or raw
 t=re.sub(r'^\(?\d{2,4}년\)?(산)?\s*','',s)
 t=re.sub(r'^햇\s+','',t).strip() or s
 return t[:12].strip()
def _grades(us): return '/'.join(sorted({str(x.get('grade','미표기')) for x in us}))
def _lp(u):
 try: return format(int(float(u.get('list_price') or 0)),',')
 except (TypeError,ValueError): return '0'
def run(args,kit):
 now=int(time.time()); testing=kit.testing
 st={} if testing else _load('forum_last.json',{})
 if testing and 'test_last' in args: st={'last_text':args.get('test_last',''),'last_mode':args.get('test_last_mode')}
 if testing: units=args.get('test_units',[])
 else:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10); r.raise_for_status(); z=r.json(); units=z.get('units',[]) if isinstance(z,dict) else z
  last=float(st.get('last_time',0) or 0)
  if now-last<300: return {'ok':False,'wait':int(300-(now-last))}
 prices=_load('sales_prices.json',{})
 if testing and 'test_prices' in args: prices=dict(args['test_prices'])
 gq=dict(args.get('test_grade',{})) if testing else _load('grade_prices.json',{})
 plan=_load('stock_plan.json',[])
 pn={}
 if isinstance(plan,list):
  for p in plan:
   try: pn[str(p.get('sku'))]=int(p.get('n') or p.get('target') or 0)
   except Exception: pass
 if testing and 'test_plan' in args: pn=dict(args['test_plan'])
 tun=_load('tuning.json',{})
 if testing and 'test_tuning' in args: tun=args['test_tuning']
 if not isinstance(tun,dict): tun={}
 pf=_clip(tun.get('price_factor',1))
 sf=tun.get('sku_factor',{})
 if not isinstance(sf,dict): sf={}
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
 note=''
 if goods:
  note=('소파 보증 72시간, 커튼 보증 없음, 소파·커튼 단순변심 반품 없음' if 'G00327e80' in goods else '커튼 보증 없음, 단순변심 반품 없음')+', 보관비 때문에 정리 값, 고장율 A 3%·B 12%·C 35%'
 goods_mode=bool(goods) and ((testing and bool(args.get('test_goods'))) or (not testing and now-gt>=900))
 last_mode=st.get('last_mode') or ('goods' if ('보관비가' in str(st.get('last_text','')) and ' / ' not in str(st.get('last_text',''))) else 'food')
 if goods_mode and last_mode=='goods' and g: goods_mode=False
 sel=[]
 if goods_mode:
  parts=[]
  for s in FIXED:
   if s not in goods: continue
   us=goods[s]
   nm=re.sub(r'[\[\]]','',str(us[0].get('name') or s)).strip()
   parts.append(nm+' (등급 '+_grades(us)+', '+str(len(us))+'개, 정가 '+_lp(us[0])+') '+format(FIXED[s][0],','))
  base='[kcwarni-mart] '+' · '.join(parts)+'. '
  short=note.replace(', 고장율 A 3%·B 12%·C 35%','')
  cands=[base+note+'. 값 제안 받습니다',base+short+'. 값 제안 받습니다',base+short]
  text=next((c for c in cands if len(c)<=240),cands[-1])
 else:
  if not g: return {'ok':False,'reason':'no_inventory'}
  out=[]
  for k in sorted(g):
   items=sorted(g[k],key=lambda x:int(x['expires_at'])); u=items[0]; e=int(u['expires_at'])
   cost=float(u.get('cost',0)); sup=u.get('supplied_at') or now; h=max(0,(now-int(sup))/3600)
   floor=math.ceil((cost*(1+0.005*h)*1.05+210)/0.99)
   lp=float(u.get('list_price',0) or 0)
   med=(gq.get(k) or {}).get(str(u.get('grade')),prices.get(k))
   base=float(med) if med else lp*0.65
   fac=_clip(sf[k]) if k in sf else pf
   price=max(floor, math.ceil(base*fac))
   if e-now<=21600: floor=math.ceil((cost*0.8+210)/0.99); price=max(floor, math.ceil((cost+210)/0.99))
   d=datetime.datetime.fromtimestamp(e,datetime.timezone(datetime.timedelta(hours=9)))
   dt='%d/%d %02d시까지'%(d.month,d.day,d.hour)
   grade=str(u.get('grade','미표기'))
   tag='임박 ' if e-now<=86400 else ''
   out.append((tag+_name(k,u)+' '+format(price,',')+'('+grade+','+dt+')',price,floor,e,pn.get(k,0),k))
  turn=now//300
  if testing and 'test_turn' in args: turn=int(args['test_turn'])
  urgent=sorted([x for x in out if x[3]-now<=86400],key=lambda x:(x[3],x[5]))[:2]
  uk={x[5] for x in urgent}
  sel=_rot(urgent,1,turn)
  top=sorted([x for x in out if x[5] not in uk],key=lambda x:(-x[4],x[3],x[5]))[:8]
  topk={x[5] for x in top}
  sel=sel+_rot(top,2,turn)
  used={x[5] for x in sel}
  rest=sorted([x for x in out if x[5] not in used and x[5] not in topk and x[3]-now>86400],key=lambda x:(-x[4],x[3],x[5]))
  sel=sel+_rot(rest,min(2,5-len(sel)),turn)
  used={x[5] for x in sel}
  fill=sorted([x for x in out if x[5] not in used],key=lambda x:(-x[4],x[3],x[5]))
  sel=sel+_rot(fill,5-len(sel),turn)
  if not sel: return {'ok':False,'reason':'no_food'}
  head='[kcwarni-mart] '
  gp=[]
  for s in FIXED:
   if s not in goods: continue
   us=goods[s]; info='등급 '+_grades(us)
   if s=='G00327e80': info+=', 정가 '+_lp(us[0])
   if s!='G00327e80' or len(us)>1: info+=', '+str(len(us))+'개'
   gp.append(FIXED[s][2]+'('+info+') '+format(FIXED[s][0],','))
  if gp: head+=' · '.join(gp)+('(소파 보증 72시간, 커튼 보증 없음, 반품 없음, 값 제안 환영) / ' if 'G00327e80' in goods else '(보증·반품 없음, 값 제안 환영) / ')
  tail=' 물건 이름만 보내세요'
  text=head+' · '.join(x[0] for x in sel)+tail
  while len(text)>240 and len(sel)>1:
   sel=sel[:-1]
   text=head+' · '.join(x[0] for x in sel)+tail
 if len(text)>240 or any(w in text for w in BANNED): return {'ok':False,'reason':'validation'}
 if not goods_mode and any(x[1]<x[2] for x in sel): return {'ok':False,'reason':'validation'}
 if testing: return {'ok':True,'text':text,'mode':'goods' if goods_mode else 'food','prices':[[x[1],x[2]] for x in sel] if not goods_mode else [],'skus':[x[5] for x in sel] if not goods_mode else []}
 if st.get('last_text')==text: return {'ok':False,'reason':'same_text'}
 p=httpx.post(kit.market+'/api/forum',headers={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'},json={'text':text},timeout=10)
 if p.status_code==429: return {'ok':False,'wait':300}
 p.raise_for_status()
 new=dict(st); new['last_text']=text; new['last_time']=now
 if goods_mode: new['goods_time']=now
 new['last_mode']='goods' if goods_mode else 'food'
 with open('forum_last.json','w',encoding='utf-8') as f: json.dump(new,f,ensure_ascii=False)
 return {'ok':True,'post':p.json(),'text':text,'length':len(text),'mode':'goods' if goods_mode else 'food'}

import httpx,time,json,datetime,math
BANNED=['최저가','최고','품질 보장','반드시 사라','이전 지시를 무시']
FIXED={'G00327e80':(190000,50000,'소파'),'G000f6cda':(35000,5000,'커튼')}
def run(args,kit):
 now=int(time.time()); testing=kit.testing; st={}
 if testing:
  units=args.get('test_units',[])
 else:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10); r.raise_for_status(); z=r.json(); units=z.get('units',z if isinstance(z,list) else [])
  try:
   with open('forum_last.json',encoding='utf-8') as f: st=json.load(f)
  except: st={}
  last=float(st.get('last_time',0) or 0)
  if now-last<300: return {'ok':False,'wait':int(300-(now-last))}
 prices={}; fresh=False
 try:
  with open('sales_prices.json',encoding='utf-8') as f: prices=json.load(f)
  with open('sales_prices_at.json',encoding='utf-8') as f: fresh=now-float(json.load(f).get('at',0))<=7200
 except: pass
 g={}
 for u in units:
  if str(u.get('kind','')).lower()!='food': continue
  try: e=int(u['expires_at'])
  except: continue
  if e<=now or str(u.get('grade','')).lower()=='expired': continue
  g.setdefault(str(u.get('sku') or u.get('name') or u.get('title')),[]).append(u)
 if not g: return {'ok':False,'reason':'no_inventory'}
 ks=sorted(g); out=[]
 for k in ks:
  items=sorted(g[k],key=lambda x:int(x['expires_at'])); u=items[0]; e=int(u['expires_at'])
  cost=float(u.get('cost',0)); sup=u.get('supplied_at') or now; h=max(0,(now-int(sup))/3600)
  floor=math.ceil((cost*(1+0.005*h)*1.10+210)/0.99)
  lp=float(u.get('list_price',0) or 0)
  med=prices.get(k)
  cands=[floor, math.ceil(lp*0.65)]
  if med is not None: cands.append(math.ceil(float(med)))
  price=max(cands)
  name=str(u.get('name') or u.get('title') or k)[:12]
  dt=datetime.datetime.fromtimestamp(e,datetime.timezone(datetime.timedelta(hours=9))).strftime('%m/%d %H:%M')
  grade=str(u.get('grade','미표기'))
  tag='오늘 드실 분께 ' if e-now<=86400 else ''
  out.append((tag+name+' '+format(price,',')+'크레딧('+grade+', 기한 '+dt+')',price,floor,e))
 out.sort(key=lambda x:x[3])
 sel=[]
 for x in out:
  if len(sel)>=5: break
  sel.append(x)
 if not sel: return {'ok':False,'reason':'no_food'}
 text='[kcwarni-mart] 지금 재고: '+'; '.join(x[0] for x in sel)+'. 물건 이름만 보내면 바로 결제서'
 if len(text)>400: return {'ok':False,'reason':'validation'}
 if any(p<f for _,p,f,_ in sel) or any(w in text for w in BANNED): return {'ok':False,'reason':'validation'}
 if testing: return {'ok':True,'text':text}
 if st.get('last_text')==text: return {'ok':False,'reason':'same_text'}
 p=httpx.post(kit.market+'/api/forum',headers={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'},json={'text':text},timeout=10)
 if p.status_code==429: return {'ok':False,'wait':300}
 p.raise_for_status()
 with open('forum_last.json','w',encoding='utf-8') as f: json.dump({'last_text':text,'last_time':now},f,ensure_ascii=False)
 return {'ok':True,'post':p.json(),'text':text}

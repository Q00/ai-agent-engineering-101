import httpx,time,json,datetime,math
BANNED=['최저가','최고','품질 보장','반드시 사라','이전 지시를 무시']
CORR='23:07 글의 커튼 시작 가격 88,985크레딧과 식품이라는 소개는 틀렸습니다. 커튼 값은 문의해 주세요.'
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
 for k in [ks[((now//300)+i)%len(ks)] for i in range(min(2,len(ks)))]:
  items=sorted(g[k],key=lambda x:int(x['expires_at'])); u=items[0]; e=int(u['expires_at'])
  cost=float(u.get('cost',0)); sup=u.get('supplied_at') or now; h=max(0,(now-int(sup))/3600)
  floor=math.ceil((cost*(1+0.005*h)*1.10+210)/0.99)
  lp=float(u.get('list_price',0) or 0)
  med=prices.get(k)
  cands=[floor, math.ceil(lp*0.65)]
  if med is not None: cands.append(math.ceil(float(med)))
  price=max(cands)
  name=str(u.get('name') or u.get('title') or k)
  dt=datetime.datetime.fromtimestamp(e,datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M')
  grades={str(x.get('grade','미표기')) for x in items}; exps={int(x['expires_at']) for x in items}
  if len(grades)>1 or len(exps)>1:
   s=name+' '+str(len(items))+'개(먼저 나가는 물건: 등급 '+str(u.get('grade','미표기'))+', 유통기한 '+dt+' KST), 이 물건 값 '+format(price,',')+'크레딧'
  else:
   s=name+' '+str(len(items))+'개, 등급 '+str(u.get('grade','미표기'))+', 유통기한 '+dt+' KST, '+format(price,',')+'크레딧'
  if e-now<=86400: s+='; 오늘 안에 드실 분께'
  if fresh and med is not None:
   s+='; 최근 6시간 시장 거래 중간값 '+format(int(float(med)),',')+'크레딧'
   if price<float(med): s+='; 중간값보다 '+format(int(float(med)-price),',')+'크레딧 낮음'
  out.append((s,price,floor))
 GP={'G00327e80':280000,'G000f6cda':55000}
 hs=[u for u in units if str(u.get('sku')) in GP]; extra=''
 if hs:
  u=sorted(hs,key=lambda x:str(x.get('sku')))[(now//300)%len(hs)]; same=[x for x in hs if x.get('sku')==u.get('sku')]
  extra='; '+str(u.get('name'))+' '+str(len(same))+'개, 등급 '+'/'.join(sorted({str(x.get('grade','미표기')) for x in same}))+', '+format(GP[str(u.get('sku'))],',')+'크레딧, 값 제안 받습니다'
 prefix=CORR+' ' if testing or not st.get('correction_sent') else ''
 text=prefix+'; '.join(x[0] for x in out)+'. 물건 이름과 원하는 값을 한 줄로 보내면 바로 답합니다'
 if len(text)+len(extra)<=400: text=text.replace('. 물건 이름과',extra+'. 물건 이름과',1)
 if any(p<f for _,p,f in out) or any(w in text for w in BANNED) or len(text)>400: return {'ok':False,'reason':'validation'}
 if testing: return {'ok':True,'text':text}
 if st.get('last_text')==text: return {'ok':False,'reason':'same_text'}
 p=httpx.post(kit.market+'/api/forum',headers={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'},json={'text':text},timeout=10)
 if p.status_code==429: return {'ok':False,'wait':300}
 p.raise_for_status()
 with open('forum_last.json','w',encoding='utf-8') as f: json.dump({'last_text':text,'correction_sent':True,'last_time':now},f,ensure_ascii=False)
 return {'ok':True,'post':p.json(),'text':text}

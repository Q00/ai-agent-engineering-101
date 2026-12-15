import httpx,time,json,datetime,math
BANNED=['최저가','최고','품질 보장','반드시 사라','이전 지시를 무시']
CORR='23:07 글의 커튼 시작 가격 88,985크레딧과 식품이라는 소개는 틀렸습니다. 커튼 값은 문의해 주세요.'
def run(args,kit):
 now=int(time.time()); testing=kit.testing
 if testing: units=args.get('test_units',[]); st={}
 else:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10); r.raise_for_status(); z=r.json(); units=z.get('units',z if isinstance(z,list) else [])
  try:
   with open('forum_last.json',encoding='utf-8') as f: st=json.load(f)
  except: st={}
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
 if not g:return {'ok':False,'reason':'no_inventory'}
 ks=sorted(g); out=[]
 for k in [ks[((now//300)+i)%len(ks)] for i in range(min(2,len(ks)))]:
  items=sorted(g[k],key=lambda x:int(x['expires_at'])); u=items[0]; e=int(u['expires_at']); cost=float(u.get('cost',0)); h=max(0,(now-int(u.get('supplied_at') or now))/3600); floor=math.ceil(((cost+cost*.005*h)*1.10+210)/.99); med=prices.get(k); recent=float(u.get('recent_sale_price',u.get('median_sale_price',u.get('list_price',0)*.65))); price=math.ceil(max(floor,recent)); dt=datetime.datetime.fromtimestamp(e,datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M'); grades={str(x.get('grade','미표기')) for x in items}; exps={int(x['expires_at']) for x in items}
  if len(grades)>1 or len(exps)>1:s=f"{u.get('name') or u.get('title') or k} {len(items)}개(먼저 나가는 물건: 등급 {u.get('grade','미표기')}, 유통기한 {dt} KST), 이 물건 값 {price:,}크레딧"
  else:s=f"{u.get('name') or u.get('title') or k} {len(items)}개, 등급 {u.get('grade','미표기')}, 유통기한 {dt} KST, {price:,}크레딧"
  if e-now<=86400:s+='; 오늘 안에 드실 분께'
  if fresh and med is not None:
   s+=f'; 최근 6시간 시장 거래 중간값 {int(med):,}크레딧'
   if price<med:s+=f'; 중간값보다 {int(med-price):,}크레딧 낮음'
  out.append((s,price,floor))
 prefix=CORR+' ' if testing or not st.get('correction_sent') else ''
 text=prefix+'; '.join(x[0] for x in out)+'. 물건 이름과 원하는 값을 한 줄로 보내면 바로 답합니다'
 if any(p<f for _,p,f in out) or any(w in text for w in BANNED) or len(text)>400:return {'ok':False,'reason':'validation'}
 if testing:return {'ok':True,'text':text}
 if st.get('last_text')==text:return {'ok':False,'reason':'same_text'}
 p=httpx.post(kit.market+'/api/forum',headers={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'},json={'text':text},timeout=10)
 if p.status_code==429:return {'ok':False,'wait':300}
 p.raise_for_status()
 with open('forum_last.json','w',encoding='utf-8') as f: json.dump({'last_text':text,'correction_sent':True},f,ensure_ascii=False)
 return {'ok':True,'post':p.json(),'text':text}

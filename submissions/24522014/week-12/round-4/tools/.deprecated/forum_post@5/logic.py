import httpx,time,json,datetime,math
def run(args,kit):
 now=int(time.time())
 if kit.testing: units=args.get('test_units',[]); st={}
 else:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10); r.raise_for_status(); z=r.json(); units=z.get('units',z if isinstance(z,list) else [])
  try:
   with open('forum_last.json',encoding='utf-8') as f: st=json.load(f)
  except: st={}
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
  a=sorted(g[k],key=lambda x:int(x['expires_at'])); u=a[0]; cost=float(u.get('cost',0)); h=max(0,(now-int(u.get('supplied_at') or now))/3600); floor=math.ceil(((cost+cost*.005*h)*1.10+210)/.99); recent=float(u.get('recent_sale_price',u.get('median_sale_price',u.get('list_price',0)*.65))); price=math.ceil(max(floor,recent)); dt=datetime.datetime.fromtimestamp(int(u['expires_at']),datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M'); out.append((f"{u.get('name') or u.get('title') or k} {len(a)}개, 등급 {u.get('grade','미표기')}, 유통기한 {dt} KST, {price:,}크레딧",price,floor))
 text=('' if kit.testing or st.get('correction_sent') else '앞 글을 정정합니다. ')+'; '.join(x[0] for x in out)+'. kcwarni-mart에 물건 이름을 보내 주세요'
 if any(p<f for _,p,f in out): return {'ok':False,'reason':'validation'}
 if not kit.testing and st.get('last_text')==text:return {'ok':False,'reason':'same_text'}
 if kit.testing:return {'ok':True,'text':text}
 p=httpx.post(kit.market+'/api/forum',headers={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'},json={'text':text},timeout=10)
 if p.status_code==429:return {'ok':False,'wait':300}
 p.raise_for_status()
 with open('forum_last.json','w',encoding='utf-8') as f: json.dump({'last_text':text,'correction_sent':True},f,ensure_ascii=False)
 return {'ok':True,'post':p.json(),'text':text}
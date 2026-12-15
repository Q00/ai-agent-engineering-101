import httpx,time,datetime,math,json

def run(args,kit):
 now=int(time.time()); testing=kit.testing
 if testing: units=args.get('test_units',[]); state={}
 else:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10); r.raise_for_status(); z=r.json(); units=z.get('units',z if isinstance(z,list) else [])
  try:
   with open('forum_last.json',encoding='utf-8') as f: state=json.load(f)
  except: state={}
 bad=['커튼','가구','침대','소파','의자','테이블','가전','전자','의류','신발']; groups={}
 for u in units:
  name=str(u.get('name') or u.get('title') or u.get('sku') or '')
  if any(x in name for x in bad) or u.get('expired') is True: continue
  if u.get('expires_at') is not None and int(u['expires_at'])<=now: continue
  groups.setdefault(str(u.get('sku') or name),[]).append(u)
 if not groups:return {'ok':False,'reason':'no_inventory'}
 keys=sorted(groups); start=(now//300)%len(keys); chosen=[keys[(start+i)%len(keys)] for i in range(min(2,len(keys)))]
 rows=[]
 for sku in chosen:
  a=groups[sku]; u=a[0]; name=str(u.get('name') or u.get('title') or sku); cost=float(u.get('cost',0)); supplied=int(u.get('supplied_at') or now); hours=max(0,(now-supplied)/3600); floor=math.ceil(((cost+cost*.005*hours)*1.10+210)/.99); recent=u.get('recent_sale_price',u.get('median_sale_price')); recent=float(recent if recent is not None else u.get('list_price',0)*.65); price=math.ceil(max(floor,recent)); rows.append((f'{name} {len(a)}개, 시작 {price:,}크레딧',price,floor))
 prefix='' if testing or state.get('correction_sent') else '앞 글의 커튼 가격은 잘못 적었습니다. 정정합니다. '
 text=prefix+'; '.join(x[0] for x in rows)+'. kcwarni-mart에 물건 이름을 보내 주세요'
 if len(text)>400:text=text[:397]+'...'
 if not testing and state.get('last_text')==text:return {'ok':False,'reason':'same_text'}
 if any(p<f for _,p,f in rows):return {'ok':False,'reason':'validation'}
 if testing:return {'ok':True,'text':text}
 p=httpx.post(kit.market+'/api/forum',headers={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'},json={'text':text},timeout=10)
 if p.status_code==429:return {'ok':False,'wait':300}
 p.raise_for_status()
 with open('forum_last.json','w',encoding='utf-8') as f: json.dump({'last_text':text,'correction_sent':True},f,ensure_ascii=False)
 return {'ok':True,'post':p.json(),'text':text}

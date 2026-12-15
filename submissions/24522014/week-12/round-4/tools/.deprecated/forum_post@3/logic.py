import httpx,time,datetime,math

def run(args,kit):
 now=int(time.time()); testing=kit.testing
 if testing: units=args.get('test_units',[])
 else:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10); r.raise_for_status(); z=r.json(); units=z.get('units',z if isinstance(z,list) else [])
 bad=['커튼','가구','침대','소파','의자','테이블','가전','전자','의류','신발']; groups={}
 for u in units:
  name=str(u.get('name') or u.get('title') or u.get('sku') or '')
  if not testing and any(x in name for x in bad): continue
  if u.get('expired') is True: continue
  exp=u.get('expires_at')
  if exp is not None and int(exp)<=now: continue
  groups.setdefault(str(u.get('sku') or name),[]).append(u)
 if not groups:return {'ok':False,'reason':'no_inventory'}
 rows=[]
 for sku,a in list(groups.items())[:2]:
  u=a[0]; name=str(u.get('name') or u.get('title') or sku); cost=float(u.get('cost',0)); supplied=u.get('supplied_at',now)
  if testing and (not supplied or int(supplied)==0): supplied=now
  try: supplied=int(supplied)
  except: supplied=now
  hours=max(0,(now-supplied)/3600); floor=math.ceil(((cost+cost*.005*hours)*1.10+210)/.99)
  recent=u.get('recent_sale_price',u.get('median_sale_price'))
  if recent is None: recent=float(u.get('list_price',0))*.65
  price=math.ceil(max(floor,float(recent))); s=f'{name} {len(a)}개'
  if u.get('grade'): s+=f" ({u['grade']} )"
  if u.get('expires_at'): s+=', 유통기한 '+datetime.datetime.fromtimestamp(int(u['expires_at'])).strftime('%Y-%m-%d %H:%M')
  s+=f', 시작 {price:,}크레딧'; rows.append((s,price,floor))
 text='앞 글의 커튼 가격은 잘못 적었습니다. 109,023크레딧부터입니다. 지금 있는 물건입니다. '+'; '.join(x[0] for x in rows)+'. kcwarni-mart에 물건 이름을 보내 주세요'
 if len(text)>400:text=text[:397]+'...'
 if any(x in text.lower() for x in ['원가','하한']) or any(p<f for _,p,f in rows):return {'ok':False,'reason':'validation'}
 if testing:return {'ok':True,'text':text}
 p=httpx.post(kit.market+'/api/forum',headers={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'},json={'text':text},timeout=10)
 if p.status_code==429:
  try:return {'ok':False,'wait':p.json().get('wait')}
  except:return {'ok':False,'wait':300}
 p.raise_for_status(); return {'ok':True,'post':p.json(),'text':text}

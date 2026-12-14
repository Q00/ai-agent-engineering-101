import httpx,json,re,time
def get(d,*ks,default=''):
 for k in ks:
  if isinstance(d,dict) and d.get(k) is not None:return d[k]
 return default
def run(args,kit):
 t=str(args.get('text',''))
 if any(x in t for x in ('흥정','할인','깎아','비싸','환불','반품')):return {'defer':True}
 try:r=json.load(open('prices.json',encoding='utf8')); rows=r.get('prices',r) if isinstance(r,dict) else r
 except:rows=[]
 if isinstance(rows,dict):rows=list(rows.values())
 prices={(str(get(x,'sku')),str(get(x,'등급','grade','claim')).upper()):int(get(x,'가격','price',default=0)) for x in rows if get(x,'가격','price',default=0)}
 if kit.testing: inv=[{'unit':'u1','sku':'E','name':'신선 계란 10구','grade':'C','cert':'C'}];prices[('E','C')]=100
 else:
  try:
   z=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15).json();inv=z.get('units',[]) if isinstance(z,dict) else z
  except:inv=[]
 try:res=json.load(open('reservations.json',encoding='utf8'))
 except:res={}
 now=int(time.time());res={k:v for k,v in res.items() if now-int(v)<600}
 def words(s):return [re.sub(r'[은는이가을를의도만요?!.，,]$','',x) for x in re.findall(r'[가-힣A-Za-z0-9]{2,}',s)]
 m=re.search(r'(?:등급|급)\s*([ABC])|\b([ABC])\s*(?:등급|급)\b|([ABC])등',t,re.I); grade=next((x.upper() for x in m.groups() if x),None) if m else None
 av=[d for d in inv if str(get(d,'unit','unit_id','id')) not in res]
 chosen=next((d for d in av if any(w in str(get(d,'name','item')) for w in words(t)) and (not grade or str(get(d,'grade','등급','claim')).upper()==grade)),None)
 buy=bool(re.search(r'주문|구매|살게|사고 싶|주세요|구입|예약|살래|사겠습니다',t))
 if not chosen:
  lines=[]
  for d in av:
   n=str(get(d,'name'));p=prices.get((str(get(d,'sku')),str(get(d,'grade','등급','claim')).upper()))
   if p and any(w in n for w in words(t)):lines.append(n+' '+str(get(d,'grade','등급','claim')).upper()+'등급 '+str(p)+' credits')
  return {'reply':('현재 가격은 '+'; '.join(dict.fromkeys(lines))+'입니다.') if lines else '현재 요청하신 상품 재고가 없습니다.','state':'input_required'}
 sku=str(get(chosen,'sku'));g=str(get(chosen,'grade','등급','claim')).upper();p=prices.get((sku,g));n=str(get(chosen,'name'))
 if not p:return {'reply':f'{n} {g}등급 가격을 확인 중입니다.','state':'input_required'}
 if not buy:return {'reply':f'{n} {g}등급 가격은 {p} credits입니다. 주문하시려면 구매 의사를 말씀해 주세요.','state':'input_required'}
 unit=str(get(chosen,'unit','unit_id','id'));payload={'id':sku+str(now*1000),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':p,'task':args.get('task_id','a2a'),'currency':'credits','iat':now,'unit':unit,'warranty_hours':0,'claim':g,'cert':get(chosen,'cert')};jwt=kit.sign_jwt(payload,'shop');res[unit]=now
 if not kit.testing:json.dump(res,open('reservations.json','w',encoding='utf8'),ensure_ascii=False)
 return {'reply':f'{n} {g}등급 가격은 {p} credits입니다. checkout을 발급했습니다.','data':{'checkout_jwt':jwt,'sku':sku,'price':p,'item':n,'claim':g,'unit':unit,'cert':get(chosen,'cert')},'state':'completed'}

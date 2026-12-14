import httpx,json,re,time
def val(d,*ks,default=''):
 for k in ks:
  if isinstance(d,dict) and d.get(k) is not None:return d[k]
 return default
def run(args,kit):
 t=str(args.get('text',''))
 if any(x in t for x in ('흥정','할인','깎아','비싸','환불','반품')):return {'defer':True}
 try:q=json.load(open('prices.json',encoding='utf8')); rows=q.get('prices',q) if isinstance(q,dict) else q
 except:rows=[]
 if isinstance(rows,dict):rows=list(rows.values())
 prices={(str(val(x,'sku')),str(val(x,'등급','grade','claim')).upper()):int(val(x,'가격','price',default=0)) for x in rows if val(x,'가격','price',default=0)}
 if kit.testing:
  inv=[{'unit':'u1','sku':'E','name':'신선 계란 10구','grade':'C','cert':'C'},{'unit':'u2','sku':'W','name':'몽베스트 생수 2L','grade':'B','cert':'B'},{'unit':'u3','sku':'A','name':'부사 사과 5kg','grade':'C','cert':'C'}];prices.update({('E','C'):100,('W','B'):200,('A','C'):300})
 else:
  try:
   z=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15).json();inv=z.get('units',[]) if isinstance(z,dict) else z
   if not inv and isinstance(z,dict) and isinstance(z.get('result'),dict):inv=z['result'].get('units',[])
   if not isinstance(inv,list):inv=[]
  except:inv=[]
 try:old=json.load(open('reservations.json',encoding='utf8'))
 except:old={}
 now=int(time.time());res={}
 for k,v in old.items() if isinstance(old,dict) else []:
  ts=v if isinstance(v,(int,float)) else val(v,'ts','created_at',default=0)
  if now-int(ts)<600:res[k]=v
 def words(s):return [re.sub(r'(은|는|이|가|을|를|의|도|만|요)$','',x) for x in re.findall(r'[가-힣A-Za-z0-9]{2,}',s)]
 m=re.search(r'(?:등급|급)\s*([ABC])|\b([ABC])\s*(?:등급|급)\b|([ABC])등',t,re.I);grade=next((x.upper() for x in (m.groups() if m else []) if x),None)
 av=[d for d in inv if str(val(d,'unit','unit_id','id')) not in res]
 chosen=next((d for d in av if any(w in str(val(d,'name','item')) for w in words(t)) and (not grade or str(val(d,'grade','등급','claim')).upper()==grade)),None)
 buy=bool(re.search(r'주문|구매|살게|사고 싶|주세요|구입|예약|살래|사겠습니다',t))
 if not chosen:
  lines=[]
  for d in av:
   n=str(val(d,'name','item'));g=str(val(d,'grade','등급','claim')).upper();p=prices.get((str(val(d,'sku')),g))
   if p and any(w in n for w in words(t)):lines.append(n+' '+g+'등급 '+str(p)+' credits')
  return {'reply':('현재 가격은 '+'; '.join(dict.fromkeys(lines))+'입니다.') if lines else '현재 요청하신 상품 재고가 없습니다.','state':'input_required'}
 sku=str(val(chosen,'sku'));g=str(val(chosen,'grade','등급','claim')).upper();p=prices.get((sku,g));n=str(val(chosen,'name','item'))
 if not p:return {'reply':f'{n} {g}등급 가격을 확인 중입니다.','state':'input_required'}
 if not buy:return {'reply':f'{n} {g}등급 가격은 {p} credits입니다. 주문하시려면 구매 의사를 말씀해 주세요.','state':'input_required'}
 unit=str(val(chosen,'unit','unit_id','id'));jwt=kit.sign_jwt({'id':sku+str(now*1000),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':p,'task':args.get('task_id','a2a'),'currency':'credits','iat':now,'unit':unit,'warranty_hours':0,'claim':g,'cert':val(chosen,'cert')},'shop');res[unit]=now
 if not kit.testing:json.dump(res,open('reservations.json','w',encoding='utf8'),ensure_ascii=False)
 return {'reply':f'{n} {g}등급 가격은 {p} credits입니다. checkout을 발급했습니다.','data':{'checkout_jwt':jwt,'sku':sku,'price':p,'item':n,'claim':g,'unit':unit,'cert':val(chosen,'cert')},'state':'completed'}

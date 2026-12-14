import httpx,json,re,time

def val(d,*ks,default=''):
 for k in ks:
  if isinstance(d,dict) and d.get(k) is not None:return d[k]
 return default

def run(args,kit):
 text=str(args.get('text',''))
 if any(x in text for x in ('흥정','할인','깎아','비싸','환불','반품','불만')): return {'defer':True}
 prices={('생수','A'):5550,('생수','B'):4280,('생수','C'):3120,('햅쌀','A'):17920,('햅쌀','C'):9160,('계란','A'):10180,('계란','B'):7550,('계란','C'):4560,('부추','A'):9300,('부추','B'):6640,('쌈채소','B'):7870,('사과','B'):6450,('사과','C'):4800}
 try:
  if kit.testing: inv=[{'sku':'W','item':'생수','unit':'u1','claim':'B'},{'sku':'E','item':'계란','unit':'u2','claim':'A'}]
  else:
   z=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15).json(); inv=z if isinstance(z,list) else z.get('inventory',z.get('items',[]))
 except: inv=[]
 try: r=json.load(open('reservations.json',encoding='utf8'))
 except: r={}
 avail=[d for d in inv if str(val(d,'unit','unit_id','id')) not in r and float(val(d,'qty','quantity','available',default=1) or 0)>0]
 names=[]
 for d in avail:
  n=str(val(d,'item','name','product'))
  if n and n not in names:names.append(n)
 gm=re.search(r'([ABC])\s*등급',text,re.I); want=gm.group(1).upper() if gm else None
 chosen=next((d for d in avail if str(val(d,'item','name','product')) in text and (not want or str(val(d,'claim','grade')).upper()==want)),None)
 if not chosen:
  lines=[]
  for n in names:
   q=[]
   for d in avail:
    g=str(val(d,'claim','grade')).upper(); p=prices.get((n,g))
    if str(val(d,'item','name','product'))==n and p and g not in q:q.append(g+ '등급 '+str(p)+' credits')
   if q:lines.append(n+': '+', '.join(q))
  return {'reply':('현재 가격은 '+'; '.join(lines)+'입니다.') if lines else '현재 재고가 없습니다.','state':'input_required'}
 n=str(val(chosen,'item','name','product')); g=str(val(chosen,'claim','grade')).upper(); p=prices.get((n,g)); buy=bool(re.search(r'주문|구매|살게|사고 싶|주세요|구입',text))
 if not buy:return {'reply':f'{n} {g}등급 가격은 {p} credits입니다. 구매하시려면 주문 의사를 말씀해 주세요.','state':'input_required'}
 unit=str(val(chosen,'unit','unit_id','id')); sku=str(val(chosen,'sku','id')); now=int(time.time())
 payload={'id':sku+str(now*1000),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':p,'task':args.get('task_id','a2a'),'currency':'credits','iat':now,'unit':unit,'warranty_hours':0,'claim':g}
 jwt=kit.sign_jwt(payload,'shop'); r[unit]=now
 if not kit.testing:json.dump(r,open('reservations.json','w',encoding='utf8'),ensure_ascii=False)
 return {'reply':f'{n} {g}등급 가격은 {p} credits입니다. checkout을 발급했습니다.','data':{'checkout_jwt':jwt,'sku':sku,'price':p,'item':n,'claim':g,'unit':unit},'state':'completed'}
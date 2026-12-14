import httpx,uuid,time,re,datetime

def run(args,kit):
 d=args.get('data') or {}; raw=str(args.get('text') or ''); text=(raw+' '+str(d)).lower()
 if kit.testing:
  units=[{'sku':'water','name':'생수','unit':'bottle-c','grade':'C','cert':'cert-c','price':2850,'cost':2400,'qty':5,'expires':'2099-12-31'},{'sku':'rice','name':'쌀','unit':'rice-b','grade':'B','cert':'cert-r','price':3100,'cost':2600,'qty':2,'expires':'2099-12-31'}]
 else:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json()['units']
 grade=None; m=re.search(r'([abc])\s*등급',text,re.I)
 if m: grade=m.group(1).upper()
 qty=1; m=re.search(r'(?:수량|quantity|qty)\s*[:=]?\s*(\d+)|(?<!\d)(\d+)\s*(?:개|병|봉|포)',text,re.I)
 if m: qty=int(next(x for x in m.groups() if x))
 sku=str(d.get('sku','')).lower(); out=[]
 aliases={'water':['생수','물','water'],'rice':['쌀','rice'],'egg':['계란','달걀','egg'],'kimchi':['김치','kimchi'],'tea':['차','tea'],'tofu':['두부','tofu']}
 for u in units:
  exp=u.get('expires') or u.get('expiry') or u.get('expires_at'); expired=False
  try: expired=bool(exp) and datetime.date.fromisoformat(str(exp)[:10])<datetime.date.today()
  except: pass
  usku=str(u.get('sku','')).lower(); hay=(usku+' '+str(u.get('name','')).lower()+' '+str(u.get('product','')).lower())
  if expired or (sku and usku!=sku) or (grade and str(u.get('grade','')).upper()!=grade): continue
  if not sku:
   matched=any(a in text and (a in hay or any(a in x for x in aliases.get(usku,[]))) for a in aliases.get(usku,[]))
   if not matched: continue
  if int(u.get('qty',u.get('quantity',0)) or 0)>=qty: out.append(u)
 if not out: return {'state':'rejected','reply':'요청하신 상품·등급·수량의 유효한 재고가 없습니다.'}
 u=out[0]; price=int(u.get('price',u.get('sale_price',u.get('unit_price',0))) or 0); cost=int(u.get('cost',u.get('unit_cost',0)) or 0)
 if price<=cost: return {'state':'rejected','reply':'현재 수익성 있는 판매 재고가 없습니다.'}
 p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
 return {'state':'completed','reply':f"{u.get('name',u['sku'])} {u['grade']}등급 {qty}개, 개당 {price}크레딧입니다.",'data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}
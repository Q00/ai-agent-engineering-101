import uuid,time,re,httpx
N={'g00b8acf0':'몽베스트 무라벨 생수 2L×6병 1팩','g08f8a849':'독도사랑 새청무 쌀 5kg','gab7c8b3d':'한계란 난각번호 1번 계란 무항생제 유정란 20구','g0746760c':'동서 둥굴레차 50T 60g'}
A={'생수':['생수','물','몽베스트'],'쌀':['쌀','새청무'],'계란':['계란','달걀','한계란'],'둥굴레':['둥굴레','둥굴레차','차']}
P={'A':3300,'B':3100,'C':2850}
def flat(x):
 if not isinstance(x,dict): return {}
 o={k:v for k,v in x.items() if k not in ('data','nested') and not isinstance(v,(dict,list))}
 for k in ('data','nested'):
  if isinstance(x.get(k),dict): o.update(flat(x[k]))
 return o
def run(args,kit):
 a=flat(args or {}); text=' '.join(str(a.get(k,'')) for k in ('text','message','sku','item','product','name','grade','claim')); low=text.lower()
 try:
  if kit.testing: units=[{'sku':s,'unit':'test-'+s,'grade':'C','expires_at':time.time()+3600} for s in ('g00b8acf0','gab7c8b3d','newsku')]
  else:
   r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json().get('units',[])
 except Exception:return {'reply':'현재 재고 확인이 어렵습니다.','state':'input_required'}
 skus={str(u.get('sku','')).lower() for u in units if u.get('sku')}; raw=str(a.get('sku') or a.get('item') or '').lower().strip(); sku=raw if raw in skus else ''
 if not sku:
  for s in sorted(skus,key=len,reverse=True):
   if re.search(r'(?<![a-z0-9])'+re.escape(s)+r'(?![a-z0-9])',low): sku=s; break
 if not sku:
  for s in skus:
   nm=N.get(s,''); key=next((k for k,v in A.items() if nm and any(w in nm for w in v)),None)
   if (nm and nm.lower() in low) or (key and any(w in low for w in A[key])): sku=s; break
 if not sku:return {'reply':'상품명 또는 정확한 SKU를 알려 주세요.','state':'input_required'}
 g=str(a.get('grade') or a.get('claim') or '').upper().strip()
 if g not in ('A','B','C'):
  m=re.search(r'(?<![A-Z])([ABC])\s*(?:등급|급)?',text,re.I); g=m.group(1).upper() if m else ''
 q=a.get('qty',a.get('quantity'))
 if q is None:
  m=re.search(r'(\d+)\s*(?:개|팩|병|세트)',text); q=m.group(1) if m else 1
 try:q=int(q)
 except:q=0
 if not 1<=q<=50:return {'reply':'요청 수량은 1개부터 50개까지입니다.','state':'input_required'}
 now=time.time(); good=[]
 for u in units:
  if str(u.get('sku','')).lower()!=sku or not u.get('unit'):continue
  ug=str(u.get('grade','')).upper()
  if ug not in ('A','B','C') or (g and ug!=g):continue
  try:
   if u.get('expires_at') is not None and float(u['expires_at'])<=now:continue
  except:continue
  good.append(u)
 good.sort(key=lambda u:float(u.get('expires_at',1e30)))
 if len(good)<q:return {'reply':f'요청 조건의 판매 가능 재고는 {len(good)}개입니다.','state':'input_required'}
 out=[]
 for u in good[:q]:
  gr=str(u['grade']).upper(); price=int(u.get('price') or u.get('selling_price') or P[gr]); payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':gr}
  if u.get('cert'):payload['cert']=u['cert']
  out.append({'unit':u['unit'],'checkout_jwt':kit.sign_jwt(payload,'shop'),'price':price,'grade':gr})
 return {'reply':f'{N.get(sku,sku)} {len(out)}개, 총 {sum(x["price"] for x in out):,}크레딧입니다. 정산 전에는 판매 완료가 아닙니다.','data':{'checkouts':out,'checkout_jwt':out[0]['checkout_jwt']},'state':'completed'}

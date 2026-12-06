import httpx,json,time,datetime

def ts(x):
 if x is None:return None
 try:return float(x)
 except (ValueError,TypeError):
  try:return datetime.datetime.fromisoformat(x.replace('Z','+00:00')).timestamp()
  except (ValueError,TypeError,AttributeError):return None

def fresh(p):
 try:return p.get('kind')=='food' and 0<float(p.get('shelf_hours') or 0)<=168
 except (ValueError,TypeError):return False

def stock_cost(plan,units,now):
 totals={'fresh':0,'keep':0}
 for u in units:
  p=plan.get(u.get('sku'))
  if p is None:continue
  exp=ts(u.get('expires_at'))
  if exp is not None and exp<=now:continue
  totals['fresh' if fresh(p) else 'keep']+=int(u.get('cost') or 0)
 return totals

def grades(p):return p['buy'] if 'buy' in p else p.get('price',{})

def shortage(sku,p,units,now):
 if not grades(p):return 0
 n=sum(1 for u in units if u.get('sku')==sku and (ts(u.get('expires_at')) is None or ts(u.get('expires_at'))>now) and str(u.get('grade','')).upper() in grades(p))
 return max(0,int(p.get('target',0))-n)

def judge(p,u,now):
 g=str(u.get('grade','')).upper();cost=u.get('cost');ex=ts(u.get('expires_at'));hours=(ex-now)/3600 if ex is not None else None
 if g not in grades(p):return False,hours,'매입 등급 아님'
 try:
  if float(cost)>float(p['max_cost'][g]):return False,hours,'최대 원가 초과'
 except (KeyError,TypeError,ValueError):return False,hours,'원가 확인 불가'
 if p.get('kind')!='goods':
  if hours is None:return False,hours,'유통기한 확인 불가'
  minimum=float(p.get('min_hours') or 0);shelf=float(p.get('shelf_hours') or 0)
  if 0<shelf<=168 and not p.get('min_hours'):minimum=.65*shelf
  if hours<minimum:return False,hours,'남은 시간 부족'
 return True,hours,None

def run(args,kit):
 if kit.testing:return {'testing':True}
 with open('plan.json',encoding='utf8') as f:plan=json.load(f)
 h={'authorization':'Bearer '+kit.token('shop')};start=time.monotonic();bought=[];declined=[];spent=0
 with httpx.Client(timeout=12) as c:
  def get(path):
   r=c.get(kit.market+path,headers=h);r.raise_for_status();return r.json()
  r=get('/api/restock');now=ts(r.get('now'));op=ts(r.get('opens_at'));close=ts(r.get('closes_at'))
  if None in (now,op,close):return {'error':'시장 시각 확인 불가'}
  wait=max(0,op-now)
  if wait>60:return {'too_early':wait}
  if now>=close:return {'error':'공급창 종료'}
  inv=get('/api/inventory');units=inv.get('units',[]);needed={};category_cost=stock_cost(plan,units,now)
  for sku,p in plan.items():needed[sku]=shortage(sku,p,units,now)
  if wait:time.sleep(wait+0.2)
  baseline=now;mark=time.monotonic();last_request=None;last_sku={};errors=[]
  def market_now():return baseline+(time.monotonic()-mark)+wait+(0.2 if wait else 0)
  def remaining():return min(160-(time.monotonic()-start),close-15-market_now())
  order=sorted(plan,key=lambda k:max(plan[k].get('price',{}).values(),default=0),reverse=True)
  while remaining()>0 and any(needed.values()):
   progressed=False
   for sku in order:
    if needed[sku]<=0:continue
    p=plan[sku];bucket='fresh' if fresh(p) else 'keep';cap=100000 if bucket=='fresh' else 250000
    if category_cost[bucket]>=cap:continue
    delay=max(0,10-(time.monotonic()-last_request) if last_request is not None else 0,125-(time.monotonic()-last_sku.get(sku,-1e9)))
    if delay>=remaining():continue
    if delay:time.sleep(delay)
    if remaining()<=0:break
    response=c.post(kit.market+'/api/supply',headers=h,json={'sku':sku,'qty':1});last_request=time.monotonic();last_sku[sku]=last_request;progressed=True
    if response.status_code==429:
     try:delay=float(response.json().get('wait',10))
     except (ValueError,TypeError):delay=10
     delay=max(0,delay)
     if delay>=remaining():break
     time.sleep(delay)
     if remaining()<=0:break
     response=c.post(kit.market+'/api/supply',headers=h,json={'sku':sku,'qty':1});last_request=time.monotonic();last_sku[sku]=last_request
    if response.status_code!=402:
     errors.append({'sku':sku,'status':response.status_code});continue
    q=response.json();arr=q.get('units') or []
    if len(arr)!=1:
     errors.append({'sku':sku,'error':'견적 단위 이상'});continue
    u=arr[0];ok,hours,why=judge(p,u,market_now());cost=u.get('cost');row={'sku':sku,'short':p.get('short',sku),'grade':u.get('grade'),'cost':cost,'hours_left':round(hours,2) if hours is not None else None}
    try:total=int(q['total']);cost=int(cost)
    except (KeyError,ValueError,TypeError):ok=False;why='견적 금액 확인 불가';total=0;cost=0
    if ok and (total<0 or spent+total>150000):ok=False;why='호출 지출 한도'
    if ok and total>100000:ok=False;why='10만 초과 승인 없음'
    if ok and category_cost[bucket]+cost>cap:ok=False;why='재고 원가 한도'
    if not ok:row['why']=why;declined.append(row);continue
    if remaining()<=0:break
    pay=q.get('pay',{})
    try:
     tx=kit.pay(pay['to'],int(pay['wei']),pay.get('data','0x'),role='shop');spent+=total
     z=c.post(kit.market+'/api/supply',headers=h,json={'quote':q['quote'],'tx_hash':tx})
     if z.is_success:
      bought.append(row);needed[sku]-=1;category_cost[bucket]+=cost;last_sku[sku]=time.monotonic()-113
     else:
      errors.append({'sku':sku,'status':z.status_code,'tx_hash':tx,'error':'결제 후 확정 실패; 재시도 전 확인'});break
    except Exception as e:
     errors.append({'sku':sku,'error':'결제 또는 확정 결과 확인 필요: '+str(e)});break
   if errors or not progressed:break
  out={'bought':bought,'declined':declined,'spent':spent,'still_needed':{k:v for k,v in needed.items() if v}}
  if errors:out['errors']=errors
  return out

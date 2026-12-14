import httpx,json,re,time

def run(args,kit):
 text=args.get('text','') or ''; d=args.get('data') or {}
 if any(x in text for x in ('추천','비교','불량','파손','환불','흥정')) and not d.get('sku'): return {'defer':True}
 sku=d.get('sku')
 if not sku:
  m=re.search(r'\b[A-Za-z][A-Za-z0-9_-]{3,}\b',text); sku=m.group(0) if m else None
 if not sku:return {'defer':True}
 acc=d.get('acceptable')
 if acc is not None and not isinstance(acc,list):return {'reply':'acceptable 목록을 확인해 주세요.','state':'input_required'}
 budget=d.get('budget')
 if budget is not None:
  try: budget=float(budget)
  except: return {'reply':'예산은 숫자로 알려 주세요.','state':'input_required'}
  if budget<0:return {'reply':'예산은 0 이상이어야 합니다.','state':'input_required'}
 try:
  with open('policy.json',encoding='utf-8') as f:p=json.load(f)
 except:return {'reply':'정책 확인이 필요합니다.','state':'input_required'}
 try:
  r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();o=r.json(); units=o.get('units',o if isinstance(o,list) else [])
 except:return {'reply':'재고 확인 중 오류가 발생했습니다.','state':'input_required'}
 if not isinstance(units,list):units=[]
 now=time.time(); minh=float(d.get('min_shelf_hours',0) or 0)
 def valid(u,want=None):
  if want and u.get('sku')!=want:return False
  if u.get('expired') or u.get('is_expired'):return False
  if acc is not None and u.get('sku') not in acc:return False
  if d.get('min_grade') is not None and str(u.get('grade',''))<str(d['min_grade']):return False
  sh=u.get('shelf_hours_remaining',u.get('remaining_shelf_hours'))
  if minh and (sh is None or float(sh)<minh):return False
  return True
 def price(u):
  try: cost=float(u.get('cost',0)); target=float(p.get('target_margin_pct',18)); low=float(p.get('min_margin_pct',6)); x=int(max(float(u.get('list_price') or 0),(cost*(1+target/100)+210)/.99+1)); net=x-int(x*.01)-210
  except:return None
  if net<=cost or (net-cost)*100/max(cost,1)<low or (budget is not None and x>budget):return None
  return x
 u=next((x for x in units if valid(x,sku)),None); pr=price(u) if u else None
 if not u or pr is None:
  for a in units:
   q=price(a)
   if a.get('sku')!=sku and valid(a) and q is not None:return {'reply':'요청 상품 대신 '+str(a.get('sku'))+'을 제안합니다. 대체품에 동의해 주세요.','state':'input_required'}
  return {'reply':'현재 조건을 만족하는 재고가 없습니다.','state':'completed'}
 payload={'id':'checkout-'+str(u.get('unit',u.get('id',sku))),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':pr,'task':args.get('task_id','a2a-'+sku),'currency':'credits','iat':int(now),'unit':u.get('unit',u.get('id')),'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':0}
 jwt=kit.sign_jwt(payload,'shop')
 return {'reply':'실제 재고와 인증서를 확인했습니다.','data':{'checkout_jwt':jwt,'sku':sku,'price':pr,'grade':u.get('grade'),'cert':u.get('cert')},'state':'completed'}

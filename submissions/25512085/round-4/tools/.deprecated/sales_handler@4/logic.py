import httpx,json,re,time
R={'A':3,'B':2,'C':1}
def run(args,kit):
 t=args.get('text','') or ''; d=args.get('data') or {}
 if any(x in t for x in ('추천','비교','불량','파손','환불','흥정')) and not d.get('sku'): return {'defer':True}
 m=re.search(r'\b[A-Za-z][A-Za-z0-9_-]{3,}\b',t); sku=d.get('sku') or (m.group(0) if m else None)
 if not sku:return {'defer':True}
 acc=d.get('acceptable'); b=d.get('budget'); mg=d.get('min_grade')
 if acc is not None and not isinstance(acc,list):return {'reply':'acceptable 목록을 확인해 주세요.','state':'input_required'}
 if b is not None:
  try:b=float(b)
  except:return {'reply':'예산은 숫자로 알려 주세요.','state':'input_required'}
  if b<0:return {'reply':'예산은 0 이상이어야 합니다.','state':'input_required'}
 if mg is not None and (not isinstance(mg,str) or mg.upper() not in R):return {'reply':'최소 등급은 A, B, C 중 하나여야 합니다.','state':'input_required'}
 mg=mg.upper() if isinstance(mg,str) else None
 try:
  with open('policy.json',encoding='utf-8') as f:p=json.load(f)
  q=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);q.raise_for_status();o=q.json()
 except Exception:return {'reply':'재고 또는 정책 확인 중 오류가 발생했습니다.','state':'input_required'}
 us=o.get('units',o if isinstance(o,list) else []);cs=o.get('catalog',[]) if isinstance(o,dict) else []
 def cat(x):
  if x.get('category') is not None:return x['category']
  z=next((v for v in cs if isinstance(v,dict) and v.get('sku')==x.get('sku')),None);return z.get('category') if z else None
 def ok(x,w=None):
  g=x.get('grade');s=x.get('shelf_hours_remaining',x.get('remaining_shelf_hours'))
  return (not w or x.get('sku')==w) and not x.get('expired') and not x.get('is_expired') and (acc is None or x.get('sku') in acc) and g in R and (not mg or R[g]>=R[mg]) and (not d.get('min_shelf_hours') or s is not None and float(s)>=float(d['min_shelf_hours']))
 def px(x):
  try:
   c=float(x.get('cost',0));v=int(max(float(x.get('list_price') or 0),(c*(1+float(p.get('target_margin_pct',18))/100)+210)/.99+1));n=v-int(v*.01)-210
   return v if n>c and (n-c)*100/max(c,1)>=float(p.get('min_margin_pct',6)) and (b is None or v<=b) else None
  except Exception:return None
 u=next((x for x in us if ok(x,sku)),None);v=px(u) if u else None
 if not u or v is None:
  c=cat(next((x for x in us if x.get('sku')==sku),{'sku':sku}))
  if c is None:return {'reply':'요청 상품의 검증된 카테고리가 없어 대체품을 제안하지 않습니다.','state':'input_required'}
  for x in us:
   if x.get('sku')!=sku and cat(x)==c and ok(x) and px(x) is not None:return {'reply':'같은 카테고리 대체품 '+str(x.get('sku'))+'을 제안합니다. 동의해 주세요.','state':'input_required'}
  return {'reply':'조건을 만족하는 재고가 없습니다.','state':'completed'}
 pay={'id':'checkout-'+str(u.get('unit',u.get('id',sku))),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':v,'task':args.get('task_id','a2a-'+sku),'currency':'credits','iat':int(time.time()),'unit':u.get('unit',u.get('id')),'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':0}
 return {'reply':'재고와 인증서를 확인했습니다.','data':{'checkout_jwt':kit.sign_jwt(pay,'shop'),'sku':sku,'price':v,'grade':u.get('grade'),'cert':u.get('cert')},'state':'completed'}

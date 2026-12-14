import httpx,json,re,time,math
R={'A':3,'B':2,'C':1}
def norm(s): return re.sub(r'[^0-9a-z가-힣]','',str(s).lower())
def run(args,kit):
 t=args.get('text','') or ''; d=args.get('data') or {}
 if any(x in t for x in ('추천','비교','불량','파손','환불','흥정')) and not d.get('sku') and not d.get('unit'): return {'defer':True}
 sku=d.get('sku'); m=re.search(r'\bG[0-9A-Za-z]+\b',t); sku=sku or (m.group(0) if m else None)
 uid_req=d.get('unit'); m=re.search(r'\bu-[0-9A-Za-z]+\b',t); uid_req=uid_req or (m.group(0) if m else None)
 mg=d.get('min_grade'); m=re.search(r'([ABC])\s*등급',t,re.I); mg=mg or (m.group(1).upper() if m else None)
 if mg and mg not in R:return {'reply':'등급은 A, B, C 중 하나로 알려 주세요.','state':'input_required'}
 m=re.search(r'([0-9][0-9,]*)\s*(?:크레딧|원)',t); budget=d.get('budget',int(m.group(1).replace(',','')) if m else None)
 try:
  with open('policy.json',encoding='utf-8') as f:p=json.load(f)
  q=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);q.raise_for_status();o=q.json()
 except Exception:return {'reply':'재고 또는 정책 확인 중 오류가 발생했습니다.','state':'input_required'}
 us=o.get('units',o if isinstance(o,list) else []); now=time.time(); reserved={}
 try:
  with open('reserved_units.json',encoding='utf-8') as f:reserved=json.load(f)
 except Exception:pass
 reserved={str(k):v for k,v in reserved.items() if isinstance(v,dict) and float(v.get('until',0))>now}
 def available(x): return x.get('grade') in R and (not mg or R[x.get('grade')]>=R[mg]) and not x.get('expired') and not x.get('is_expired') and str(x.get('unit',x.get('id'))) not in reserved
 candidates=[x for x in us if available(x) and (str(x.get('unit',x.get('id')))==str(uid_req) if uid_req else (x.get('sku')==sku if sku else norm(x.get('name','')) in norm(t)))]
 if uid_req and not candidates:return {'reply':'지정하신 실물은 현재 예약 가능하지 않습니다.','state':'completed'}
 if not sku and not uid_req and not candidates:return {'defer':True}
 if not sku and not uid_req and candidates and len({norm(x.get('name','')) for x in candidates})>1:return {'reply':'상품 SKU를 알려 주세요.','state':'input_required'}
 u=next(iter(candidates),None)
 if not u:return {'reply':'요청하신 SKU는 현재 예약 가능한 재고가 없습니다.','state':'completed'}
 c=float(u.get('cost',0)); target=float(p.get('target_margin_pct',18)); minimum=float(p.get('min_margin_pct',6)); target_price=math.ceil((c*(1+target/100)+210)/.99); urgent=bool(u.get('expires_at')) and float(u['expires_at'])-now<=42*60
 min_price=math.ceil((c+211)/.99) if urgent else math.ceil((c*(1+minimum/100)+210)/.99)
 v=int(budget) if budget is not None and int(budget)>=min_price and int(budget)<target_price else target_price
 if urgent and budget is None:v=min_price
 net=v-math.floor(v*.01)-210
 if net<=c:return {'reply':'요청 조건을 만족하며 현재 예약 가능한 재고가 없습니다.','state':'completed'}
 uid=str(u.get('unit',u.get('id'))); reserved[uid]={'until':now+120,'task_id':args.get('task_id','')}
 try:
  with open('reserved_units.json','w',encoding='utf-8') as f:json.dump(reserved,f,ensure_ascii=False)
 except Exception:return {'reply':'예약 기록 중 오류가 발생했습니다.','state':'input_required'}
 pay={'id':'checkout-'+uid,'shop':kit.name,'shop_url':kit.shop_url,'item':u.get('sku'),'price':v,'task':args.get('task_id','a2a-'+str(u.get('sku'))),'currency':'credits','iat':int(now),'unit':uid,'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':0}
 exp=time.strftime('%Y-%m-%d %H:%M UTC',time.gmtime(float(u.get('expires_at',0)))) if u.get('expires_at') else '표기 정보 없음'; note=' 소비기한 임박 긴급가입니다.' if urgent else ''
 return {'reply':str(u.get('name'))+' 1개를 120초 예약했습니다. SKU는 '+str(u.get('sku'))+', 실제 등급은 '+str(u.get('grade'))+', 판매가는 '+str(v)+'크레딧입니다.'+note+' 시장 재고상 이상 표기는 없으며 소비기한은 '+exp+'입니다.','data':{'checkout_jwt':kit.sign_jwt(pay,'shop'),'sku':u.get('sku'),'price':v,'grade':u.get('grade'),'unit':uid,'cert':u.get('cert')},'state':'completed'}

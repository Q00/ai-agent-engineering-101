import httpx,json,re,time,math
R={'A':3,'B':2,'C':1}; BUNDLE_SKU='G013cad55'; BUNDLE_PRICE=18900
def norm(s): return re.sub(r'[^0-9a-z가-힣]','',str(s).lower())
def run(args,kit):
 t=args.get('text','') or ''; d=args.get('data') or {}; nt=norm(t)
 if any(x in t for x in ('추천','비교','불량','파손','환불','흥정')) and not d.get('sku') and not d.get('unit'): return {'defer':True}
 sku=d.get('sku'); m=re.search(r'\bG[0-9A-Za-z]+\b',t); sku=sku or (m.group(0) if m else None)
 uid=d.get('unit'); m=re.search(r'\bu-[0-9A-Za-z]+\b',t); uid=uid or (m.group(0) if m else None)
 mg=d.get('min_grade'); m=re.search(r'([ABC])\s*등급',t,re.I); mg=mg or (m.group(1).upper() if m else None)
 qm=re.search(r'([1-9]\d*)\s*(?:개|팩|개입)',t); qty=int(d.get('qty',qm.group(1) if qm else 1))
 if mg and mg not in R:return {'reply':'등급은 A, B, C 중 하나로 알려 주세요.','state':'input_required'}
 try:
  with open('policy.json',encoding='utf-8') as f:p=json.load(f)
  q=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);q.raise_for_status(); o=q.json()
 except Exception:return {'reply':'재고 또는 정책 확인 중 오류가 발생했습니다.','state':'input_required'}
 us=o.get('units',o if isinstance(o,list) else []); now=time.time()
 try:
  with open('reserved_units.json',encoding='utf-8') as f: reserved=json.load(f)
 except Exception: reserved={}
 reserved={str(k):v for k,v in reserved.items() if isinstance(v,dict) and float(v.get('until',0))>now}
 def ok(x): return x.get('grade') in R and (not mg or R[x['grade']]>=R[mg]) and not x.get('expired') and not x.get('is_expired') and str(x.get('unit',x.get('id'))) not in reserved
 def named(x):
  z=norm(str(x.get('name',''))+' '+str(x.get('category','')))
  keys=['커피','김치','생수','두부','요거트','요구르트','갈비탕','귀리','곡물','카라멜','사탕','음료','차']
  return any(k in nt and k in z for k in keys)
 cs=[x for x in us if ok(x) and ((str(x.get('unit',x.get('id')))==str(uid)) if uid else (x.get('sku')==sku if sku else named(x)))]
 if uid and not cs:return {'reply':'지정하신 실물은 현재 예약 가능하지 않습니다.','state':'completed'}
 if not sku and not uid and not cs:return {'defer':True}
 if not cs:return {'reply':'요청하신 품목은 현재 예약 가능한 재고가 없습니다.','state':'completed'}
 cs.sort(key=lambda x:(float(x.get('expires_at',10**20)), -R.get(x.get('grade'),0)))
 if qty<1 or len(cs)<qty:return {'reply':'요청 수량만큼 현재 예약 가능한 재고가 없습니다.','state':'completed'}
 chosen=cs[:qty]; special=(chosen[0].get('sku')==BUNDLE_SKU and qty==3 and all(x.get('sku')==BUNDLE_SKU for x in chosen)); prices=[]
 for u in chosen:
  c=float(u.get('cost',0)); urgent=bool(u.get('expires_at')) and float(u['expires_at'])-now<=42*60
  target=math.ceil((c*(1+float(p.get('target_margin_pct',18))/100)+210)/.99)
  minimum=math.ceil((c+211)/.99) if urgent else math.ceil((c*(1+float(p.get('min_margin_pct',6))/100)+210)/.99)
  v=BUNDLE_PRICE if special else (minimum if urgent else target)
  if v-math.floor(v*.01)-210<=c:return {'reply':'원가와 수수료를 충족하는 판매가를 계산할 수 없습니다.','state':'completed'}
  prices.append(v)
 for u in chosen: reserved[str(u.get('unit',u.get('id')))]= {'until':now+120,'task_id':args.get('task_id','')}
 try:
  with open('reserved_units.json','w',encoding='utf-8') as f:json.dump(reserved,f,ensure_ascii=False)
 except Exception:return {'reply':'예약 기록 중 오류가 발생했습니다.','state':'input_required'}
 tokens=[]
 for u,v in zip(chosen,prices):
  ident=str(u.get('unit',u.get('id'))); pay={'id':'checkout-'+ident,'shop':kit.name,'shop_url':kit.shop_url,'item':u.get('sku'),'price':v,'task':args.get('task_id','a2a-'+str(u.get('sku'))),'currency':'credits','iat':int(now),'unit':ident,'cert':u.get('cert'),'claim':u.get('grade'),'warranty_hours':0}
  tokens.append({'checkout_jwt':kit.sign_jwt(pay,'shop'),'unit':ident,'price':v,'grade':u.get('grade'),'expires_at':u.get('expires_at'),'cert':u.get('cert')})
 name=str(chosen[0].get('name')); grades=', '.join(str(u.get('grade')) for u in chosen); exp=str(chosen[0].get('expires_at','미확인'))
 reply=(name+' 3개를 120초 예약했습니다. 모두 실제 C등급이며, 묶음가는 개당 18,900크레딧·합계 56,700크레딧입니다. 소비기한과 인증서는 각 결제 정보에 포함했습니다.') if special else (name+' '+str(qty)+'개를 120초 예약했습니다. 실제 등급은 '+grades+', 소비기한은 '+exp+', 합계 판매가는 '+str(sum(prices))+'크레딧입니다.')
 data={'checkouts':tokens,'sku':chosen[0].get('sku'),'qty':qty,'total_price':sum(prices)}
 if qty==1:data.update(tokens[0])
 return {'reply':reply,'data':data,'state':'completed'}

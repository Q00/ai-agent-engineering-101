import time

def run(a,kit):
 sku=a.get('requested_sku'); qty=a.get('qty'); budget=a.get('budget'); category=a.get('use_category'); inv=a.get('inventory'); prices=a.get('prices')
 if not isinstance(sku,str) or not sku or type(qty)!=int or qty<1 or type(budget)!=int or budget<0 or not isinstance(category,str) or not category: return {'error':'need_sku_qty_budget_and_use'}
 if not isinstance(inv,dict) or not isinstance(inv.get('units'),list) or not isinstance(prices,dict): return {'error':'inventory_or_pricing_unavailable'}
 groups={}; now=time.time()
 for u in inv['units']:
  if not isinstance(u,dict): continue
  s=u.get('sku'); uid=u.get('unit'); expiry=u.get('expires_at')
  if not isinstance(s,str) or not s or s==sku or u.get('category')!=category or not isinstance(uid,str) or not uid or u.get('status','available')!='available': continue
  if not isinstance(u.get('name'),str) or not u['name'] or type(u.get('cost'))!=int or u['cost']<0: continue
  if u.get('kind')=='food' and expiry is None: continue
  if expiry is not None and (type(expiry) not in (int,float) or expiry<=now): continue
  groups.setdefault(s,{})[uid]=u
 candidates=[]
 for s,us in groups.items():
  p=prices.get(s)
  if not isinstance(p,dict) or p.get('not_an_approval') is not True or p.get('payment_path_input')!='r4-checkout/1' or p.get('buyer_type_input') not in ('customer','agent') or not p.get('verification_source_input'): continue
  ids=p.get('units'); price=p.get('initial_price'); minimum=p.get('minimum'); alpha=p.get('alpha_bps'); ref=p.get('reference_price_input'); source=p.get('reference_source_input')
  if not isinstance(ids,list) or len(ids)!=qty or any(not isinstance(x,str) for x in ids) or len(set(ids))!=qty or any(x not in us for x in ids): continue
  if type(price)!=int or type(minimum)!=int or type(alpha)!=int or type(ref)!=int or ref<=0 or not isinstance(source,str) or not source.strip() or p.get('reference_verification')!='caller_supplied_not_independently_verified': continue
  if alpha<2000 or (alpha-2000)%50 or price!=(ref*(10000+alpha)+9999)//10000 or price<=minimum or price>budget or p.get('cost')!=sum(us[x]['cost'] for x in ids): continue
  if alpha>2000 and (ref*(10000+alpha-50)+9999)//10000>minimum: continue
  u=us[ids[0]]
  candidates.append({'sku':s,'name':u['name'],'total':price,'alpha_bps':alpha,'reason':'요청하신 용도와 같은 상품 분류이며 필요한 수량이 있고 총액이 예산 이내입니다.','units':ids})
 candidates.sort(key=lambda x:(x['total'],x['sku']))
 return {'candidates':candidates[:2],'message':'선택하시면 새 SKU로 제안을 요청해 주세요. 재고·구매자 유형·결제 경로를 다시 확인합니다.' if candidates else '조건에 맞는 확인된 대안이 없습니다.','checkout_issued':0,'not_a_sale':True,'caller_must_verify_sources_and_recheck_stock':True}

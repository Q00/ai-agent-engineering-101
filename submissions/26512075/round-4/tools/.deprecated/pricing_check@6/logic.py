import time

def run(a,kit):
 sku=a.get('sku'); qty=a.get('qty'); units=a.get('units'); typ=a.get('buyer_type')
 if not isinstance(sku,str) or not sku or type(qty)!=int or qty<1: return {'error':'invalid_request'}
 if typ not in ('customer','agent') or not isinstance(a.get('verification_source'),str) or not a['verification_source'].strip(): return {'error':'unverified_type'}
 if a.get('payment_path')!='r4-checkout/1': return {'error':'unverified_payment_path'}
 if qty!=1: return {'error':'multi_unit_checkout_allocation_unverified','message':'다수량은 단위별 결제 및 수수료 배분을 확인할 때까지 가격 확정을 보류합니다.'}
 if not isinstance(units,list): return {'error':'invalid_stock'}
 matches=[]; seen=set(); now=time.time()
 for u in units:
  if not isinstance(u,dict) or u.get('sku')!=sku: continue
  uid=u.get('unit')
  if not isinstance(uid,str) or not uid or uid in seen or u.get('status','available')!='available': continue
  exp=u.get('expires_at')
  if u.get('kind')=='food' and exp is None: continue
  if exp is not None and (type(exp) not in (int,float) or exp<=now): continue
  if type(u.get('cost'))!=int or u['cost']<0: continue
  seen.add(uid); matches.append(u)
 if len(matches)<qty: return {'error':'stock_or_sku_mismatch'}
 selected=matches[:qty]; cost=sum(u['cost'] for u in selected)
 bps=a.get('market_fee_bps'); network=a.get('network_fee_credits')
 if type(bps)!=int or not 0<=bps<10000 or type(network)!=int or network<0: return {'error':'invalid_fees'}
 factor=1110 if typ=='customer' else 1118
 def fee(p): return p*bps//10000+network
 def meets(p): return (p-fee(p))*1000>=cost*factor
 lo=0; hi=max(1,cost*3+network+100)
 while not meets(hi): hi*=2
 while lo<hi:
  mid=(lo+hi)//2
  if meets(mid): hi=mid
  else: lo=mid+1
 out={'buyer_type_input':typ,'payment_path_input':a['payment_path'],'verification_source_input':a['verification_source'],'cost':cost,'units':[u['unit'] for u in selected],'minimum':lo,'fee_bps':bps,'network_fee':network,'not_an_approval':True,'verification':'caller_supplied_not_independently_verified'}
 ref=a.get('reference_price'); source=a.get('reference_source')
 valid=(a.get('reference_verified') is True and a.get('reference_sku')==sku and type(a.get('reference_qty'))==int and a['reference_qty']==qty and type(ref)==int and ref>0 and isinstance(source,str) and bool(source.strip()))
 if valid:
  steps=max(0,(lo*10000-ref*12000)//(ref*50)+1)
  alpha=2000+steps*50
  initial=(ref*(10000+alpha)+9999)//10000
  plus=(initial*105+99)//100; minus=(initial*975+999)//1000
  out.update({'reference_price_input':ref,'reference_source_input':source,'reference_verification':'caller_supplied_not_independently_verified','alpha_bps':alpha,'initial_price':initial,'comparison_experiments_only':{'plus_5_percent':{'price':plus,'eligible':plus>lo},'minus_2_5_percent':{'price':minus,'eligible':minus>lo}}})
 else: out['initial_price_error']='reference_unverified_or_mismatch'
 if 'offer' in a:
  p=a['offer']
  if type(p)!=int or p<0: out['offer_error']='invalid_offer'
  else:
   f=fee(p); ok=meets(p)
   out.update({'offer':p,'market_fee':p*bps//10000,'seller_fee_total':f,'net_proceeds':p-f,'net_profit':p-f-cost,'offer_meets_minimum':ok,'discount_room':max(0,p-lo),'shortfall':max(0,lo-p)})
 return out

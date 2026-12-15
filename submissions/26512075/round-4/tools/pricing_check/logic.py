import time

def run(a,kit):
 sku=a.get('sku'); qty=a.get('qty'); typ=a.get('buyer_type')
 if not isinstance(sku,str) or not sku or type(qty)!=int or qty<1: return {'error':'invalid_request'}
 if typ not in ('customer','agent') or not isinstance(a.get('verification_source'),str) or not a['verification_source'].strip(): return {'error':'unverified_type'}
 if a.get('payment_path')!='r4-checkout/1': return {'error':'unverified_payment_path'}
 units=a.get('units')
 if not isinstance(units,list): return {'error':'invalid_stock'}
 selected=[]; seen=set(); now=time.time()
 for u in units:
  if not isinstance(u,dict) or u.get('sku')!=sku: continue
  uid=u.get('unit'); exp=u.get('expires_at')
  if not isinstance(uid,str) or not uid or uid in seen or u.get('status','available')!='available': continue
  if u.get('kind')=='food' and exp is None: continue
  if exp is not None and (type(exp) not in (int,float) or exp<=now): continue
  seen.add(uid); selected.append(u)
 if len(selected)<qty: return {'error':'stock_or_sku_mismatch','available_selected_units':len(selected),'required_qty':qty}
 chosen=selected[:qty]; costs=[u.get('cost') for u in chosen]
 if any(type(c)!=int or c<=0 for c in costs): return {'error':'invalid_actual_cost','message':'선택한 모든 재고의 실제 매입원가가 양의 정수로 확인될 때까지 제안을 보류합니다.'}
 cost=sum(costs); bps=a.get('market_fee_bps'); network=a.get('network_fee_credits')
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
 steps=max(0,(lo*10000-cost*12000)//(cost*50)+1); alpha=2000+steps*50
 initial=(cost*(10000+alpha)+9999)//10000
 plus=(initial*105+99)//100; minus=(initial*975+999)//1000
 min_fee=fee(lo); min_net=lo-min_fee
 out={'buyer_type_input':typ,'payment_path_input':a['payment_path'],'verification_source_input':a['verification_source'],'verification':'caller_supplied_not_independently_verified','qty':qty,'cost':cost,'unit_costs':costs,'units':[u['unit'] for u in chosen],'minimum':lo,'minimum_fee':min_fee,'minimum_net_proceeds':min_net,'minimum_net_profit':min_net-cost,'required_profit_bps':factor-1000,'fee_bps':bps,'network_fee':network,'fee_rounding':'floor_proportional_then_add_fixed','not_an_approval':True,'pricing_basis':'selected_units_actual_cost','alpha_bps':alpha,'alpha_percent':alpha/100,'initial_price':initial,'comparison_experiments_only':{'plus_5_percent':{'price':plus,'eligible':plus>lo},'minus_2_5_percent':{'price':minus,'eligible':minus>lo}}}
 if 'offer' in a:
  p=a['offer']
  if type(p)!=int or p<0: out['offer_error']='invalid_offer'
  else:
   proportional=p*bps//10000; f=proportional+network; proceeds=p-f
   out.update({'offer':p,'market_fee':proportional,'seller_fee_total':f,'net_proceeds':proceeds,'net_profit':proceeds-cost,'offer_meets_minimum':meets(p),'discount_room':p-lo if p>=lo else 0,'shortfall':lo-p if p<lo else 0})
 return out

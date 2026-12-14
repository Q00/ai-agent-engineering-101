import json,time,math
from pathlib import Path
G={'A':3,'B':2,'C':1}
PROFILE='turnover-v1'
def _pint(x):
 return type(x)==int and x>0
def _num(x):
 return isinstance(x,(int,float)) and not isinstance(x,bool)
def _fin(x):
 return _num(x) and math.isfinite(x)
def _list_price(raw,sku):
 r=raw.get('raw') if isinstance(raw.get('raw'),dict) else {}
 cat=r.get('catalog',raw.get('catalog'))
 if isinstance(cat,dict) and isinstance(cat.get('items'),list):cat=cat['items']
 item=None
 if isinstance(cat,dict):item=cat.get(sku)
 elif isinstance(cat,list):
  hits=[x for x in cat if isinstance(x,dict) and x.get('sku')==sku]
  if len(hits)!=1:return None
  item=hits[0]
 if not isinstance(item,dict):return None
 lp=item.get('list_price')
 return lp if _pint(lp) else None
def run(a,k):
 p=Path('state/shop/evidence.json');raw=json.loads(Path('state/shop/evidence_raw.json').read_text());e=json.loads(p.read_text());q=json.loads(Path('state/shop/supply_quote.json').read_text());now=time.time()
 eo=e.get('observed_at');lo=raw.get('ledger_observed_at',0)
 if not _num(eo) or eo!=raw.get('observed_at') or not 0<=now-eo<=900 or not _num(lo) or not 0<=now-lo<=900:return {'status':'rejected','reason':'stale_snapshot'}
 obj=q.get('response',{})
 if not isinstance(obj,dict):obj={}
 ttl=obj.get('expires_in');observed=q.get('observed_at')
 if q.get('status')!='quoted' or not _num(ttl) or not _num(observed) or not 0<=now-observed<ttl:return {'status':'rejected','reason':'quote_expired'}
 units=obj.get('units',[]);sku=q.get('sku')
 if not isinstance(units,list) or len(units)!=1 or not isinstance(units[0],dict):return {'status':'rejected','reason':'quote_mismatch'}
 u=units[0];cost=u.get('cost');total=obj.get('total');goods=obj.get('goods');storage=obj.get('storage');forum=obj.get('forum_fees')
 if u.get('sku')!=sku or u.get('grade') not in ('A','B','C') or u.get('kind') not in ('goods','food') or any(type(x)!=int or x<0 for x in (cost,total,goods,storage,forum)) or cost!=goods or total!=goods+storage+forum:return {'status':'rejected','reason':'quote_mismatch'}
 if u['kind']=='food':
  fr=raw.get('raw') if isinstance(raw.get('raw'),dict) else {};frs=fr.get('restock');frr=raw.get('restock_received_at');fro=raw.get('observed_at')
  frn=frs.get('now') if isinstance(frs,dict) else None
  if not isinstance(frs,dict) or type(frs.get('round'))!=int or frs.get('round')!=4 or not _fin(frn) or frn<=0 or not _fin(frr) or not _fin(fro) or not fro<=frr<=now or now-frr>900:return {'status':'rejected','reason':'invalid_market_clock'}
  exp=u.get('expires_at')
  if not _fin(exp):return {'status':'rejected','reason':'food_shelf'}
  rem=exp-(frn+(now-frr))
  if rem<=172800:return {'status':'rejected','reason':'food_shelf'}
  shelf=math.floor(rem)
 grade=u['grade']
 pol=a.get('_shop_policy') if isinstance(a,dict) else None
 pol=pol if isinstance(pol,dict) else {}
 plan=pol.get('analyst_plan')
 plan=plan if isinstance(plan,dict) else {}
 targets=plan.get('targets');target=None
 if isinstance(targets,list):
  hits=[t for t in targets if isinstance(t,dict) and t.get('sku')==sku]
  if len(hits)>1:return {'status':'rejected','reason':'plan_target_ambiguous'}
  target=hits[0] if hits else None
 pricing={};esp=None;mx=None
 if target is not None:
  mg=target.get('min_grade')
  if mg is not None and (not isinstance(mg,str) or mg not in G or G[grade]<G[mg]):return {'status':'rejected','reason':'grade_below_minimum','grade':grade,'min_grade':mg}
  mx=target.get('max_total_credits')
  if mx is not None and (type(mx)!=int or mx<0 or total>mx):return {'status':'rejected','reason':'over_max_total','total':total,'max_total_credits':mx}
  pricing=target.get('pricing') if isinstance(target.get('pricing'),dict) else {}
  esp=pricing.get('expected_sale_price')
  if esp is not None and not _pint(esp):return {'status':'rejected','reason':'invalid_plan_price'}
 plan_id=plan.get('plan_id',plan.get('id'))
 r0=raw.get('raw') if isinstance(raw.get('raw'),dict) else {}
 ep0=pol.get('execution_pricing');sr=None;mn=None;sseqs=None
 if isinstance(ep0,dict) and ep0.get('sale_reference') is not None:
  sr=ep0.get('sale_reference')
  if sr!='recent-v1' or ep0.get('profile')!=PROFILE:return {'status':'rejected','reason':'invalid_pricing_profile','detail':'unknown_sale_reference'}
  rs=r0.get('restock');rr=raw.get('restock_received_at')
  rn=rs.get('now') if isinstance(rs,dict) else None
  if not _fin(rn) or rn<=0 or type(rs.get('round'))!=int or rs.get('round')!=4 or not _fin(rr) or not eo<=rr<=now:return {'status':'rejected','reason':'invalid_market_clock'}
  mn=rn+(now-rr)
 ledger=r0.get('ledger',[])
 if not isinstance(ledger,list):ledger=[]
 matches=[]
 if sr is None:
  for x in ledger:
   if not isinstance(x,dict) or x.get('kind')!='settle' or x.get('seq') is None:continue
   v=x.get('data')
   if not isinstance(v,dict):continue
   amt=v.get('amount')
   if (v.get('sku')==sku or v.get('item')==sku) and v.get('grade')==grade and type(amt)==int and amt>0:matches.append((amt,x['seq']))
 else:
  rows={}
  for x in ledger:
   if not isinstance(x,dict) or x.get('kind')!='settle':continue
   v=x.get('data')
   if not isinstance(v,dict) or not (v.get('sku')==sku or v.get('item')==sku) or v.get('grade')!=grade:continue
   amt=v.get('amount');sq=x.get('seq');ts=x.get('ts',v.get('ts'));sh=v.get('shop')
   if not _pint(amt) or not _pint(sq) or not _fin(ts) or not 0<=mn-ts<=21600 or not isinstance(sh,str) or not sh.strip():continue
   rec=(ts,sq,amt,sh)
   if sq in rows and rows[sq]!=rec:return {'status':'rejected','reason':'conflicting_sale_seq','seq':sq}
   rows[sq]=rec
  matches=sorted(rows.values(),key=lambda m:(m[0],m[1]),reverse=True)[:5]
  sseqs=[m[1] for m in matches]
 drc=None;lp=None;qty=None;actual=None;seq=None;basis=pricing.get('basis')
 if matches and sr is None:
  actual,seq=min(matches,key=lambda m:m[0]);price=min(actual,esp) if esp is not None else actual;source='public_sale'
 elif matches:
  lp=_list_price(raw,sku)
  if lp is None:return {'status':'rejected','reason':'missing_catalog_list_price'}
  pool=sorted(matches,key=lambda m:(m[2],m[1]))
  ch=pool[(len(pool)-1)//2] if len(pool)>=3 and len({m[3] for m in pool})>=2 else pool[0]
  actual=ch[2];seq=ch[1];price=min([actual,lp]+([esp] if esp is not None else []));source='recent_public_sales'
 else:
  if target is not None:
   drc=target.get('direct_request_count')
   if drc is None and isinstance(pol.get('direct_request_counts'),dict):drc=pol['direct_request_counts'].get(sku)
   qty=target.get('qty',target.get('quantity',1))
  if target is None or type(drc)!=int or drc<2 or type(qty)!=int or qty!=1 or esp is None or not isinstance(basis,str) or not basis.strip() or type(mx)!=int:return {'status':'rejected','reason':'no_same_grade_public_sale'}
  lp=_list_price(raw,sku)
  if lp is None:return {'status':'rejected','reason':'missing_catalog_list_price'}
  price=min(esp,lp);source='repeated_direct_demand'
 fees=e.get('fees') if isinstance(e.get('fees'),dict) else {};rules=e.get('rules') if isinstance(e.get('rules'),dict) else {};money=e.get('money') if isinstance(e.get('money'),dict) else {}
 bps=fees.get('seller_bps');fixed=fees.get('seller_fixed');hold_bps=rules.get('storage_per_day_bps');gas=money.get('gas_reserve_wei');scale=money.get('credit_wei')
 if any(type(v)!=int or v<0 for v in (bps,fixed,hold_bps,gas)) or type(scale)!=int or scale<=0 or gas<=0:return {'status':'rejected','reason':'missing_cost_evidence'}
 gas_cost=(gas+scale-1)//scale
 ep=pol.get('execution_pricing');mode=None;gc=None
 if ep is not None:
  if not isinstance(ep,dict):return {'status':'rejected','reason':'invalid_pricing_profile','detail':'not_object'}
  pf=ep.get('profile')
  if pf is not None:
   if pf!=PROFILE:return {'status':'rejected','reason':'invalid_pricing_profile','detail':'unknown_profile'}
   gc=ep.get('gas_credits');sb=ep.get('seller_bps');sf=ep.get('seller_fixed');st=ep.get('storage_bps')
   if any(type(v)!=int for v in (gc,sb,sf,st)) or sb!=bps or sf!=fixed or st!=hold_bps:return {'status':'rejected','reason':'invalid_pricing_profile','detail':'cost_mismatch'}
   if gc<=0 or gc>gas_cost:return {'status':'rejected','reason':'invalid_pricing_profile','detail':'gas_credits','max_gas_credits':gas_cost}
   mode=PROFILE
 hs=86400;mpp=None
 if mode==PROFILE:
  if 'holding_seconds' in ep:
   hv=ep.get('holding_seconds')
   if type(hv)!=int or hv not in (21600,86400):return {'status':'rejected','reason':'invalid_pricing_profile','detail':'holding_seconds'}
   if hv==21600:
    vb=pol.get('validation_batch');vb=vb if isinstance(vb,dict) else {}
    if vb.get('enabled') is not True or vb.get('mode')!='held-skus' or vb.get('status')!='acquiring':return {'status':'rejected','reason':'invalid_pricing_profile','detail':'holding_seconds_batch'}
    hu=vb.get('held_units');hc=vb.get('held_sku_count');eu=e.get('units')
    if type(hu)!=int or type(hc)!=int or type(eu)!=list or not all(type(u)==dict and type(u.get('sku'))==str and u.get('sku').strip()!='' for u in eu):return {'status':'rejected','reason':'invalid_pricing_profile','detail':'holding_seconds_inventory'}
    hs=[u['sku'] for u in eu];mh=vb.get('max_held_skus');dp=vb.get('max_units_per_sku');pr=vb.get('profitable_rebuy_skus',[])
    if type(mh)!=int or not 1<=mh<=10 or type(dp)!=int or not 1<=dp<=2 or type(pr)!=list or len(eu)>=mh or hu!=len(eu) or hc!=len(set(hs)):return {'status':'rejected','reason':'invalid_pricing_profile','detail':'holding_seconds_inventory'}
    if hs.count(sku)>=(dp if sku in pr else 1):return {'status':'rejected','reason':'invalid_pricing_profile','detail':'holding_seconds_inventory'}
   hs=hv
  if 'min_profit_percent' in ep:
   mpp=ep.get('min_profit_percent')
   if type(mpp)!=int or mpp!=5:return {'status':'rejected','reason':'invalid_pricing_profile','detail':'min_profit_percent'}
 if mode==PROFILE:gas_plan=gc;risk=0;req=max(1,(price*(mpp if mpp is not None else 1)+99)//100)
 else:gas_plan=gas_cost;risk=(price*5+99)//100;req=(price+19)//20
 hold=(cost*hold_bps+9999)//10000;hold_cost=(cost*hold_bps*hs+863999999)//864000000;seller_fee=(price*bps+9999)//10000
 net=price-seller_fee-fixed-total-hold_cost-risk-gas_plan
 if net<=0:return {'status':'rejected','reason':'nonpositive_profit','estimated':net,'reference_price':price}
 if net<req:return {'status':'rejected','reason':'insufficient_profit','estimated':net,'reference_price':price,'required_min':req}
 eb={'source':source,'quote':obj.get('quote'),'reference_price':price,'sale_seq':seq,'grade':grade,'holding_one_day':hold,'holding_seconds':hs,'holding_cost_credits':hold_cost,'risk_5_percent':risk,'gas_reserve_credits':gas_plan,'seller_bps':bps,'seller_fee':seller_fee,'seller_fixed':fixed,'all_in_cost':total,'quote_observed_at':observed,'plan_id':plan_id,'plan_expected_sale_price':esp}
 if mode==PROFILE:eb['pricing_profile']=PROFILE
 if source=='public_sale':eb['actual_sale_price']=actual
 elif source=='recent_public_sales':eb.update({'actual_sale_price':actual,'catalog_list_price':lp,'estimated_revenue':True,'confirmed_sale':False})
 else:eb.update({'direct_request_count':drc,'catalog_list_price':lp,'pricing_basis':basis,'estimated_revenue':True,'confirmed_sale':False,'qty':1})
 if sr is not None:eb.update({'sale_reference':sr,'sale_seqs':sseqs,'market_reference_at':mn})
 e.setdefault('catalog',{}).setdefault(sku,{}).update({'kind':u['kind'],'unit_cost_credits':cost,'expected_net_profit_credits':net,'shelf_seconds':shelf if u['kind']=='food' else None,'estimate_basis':eb})
 p.write_text(json.dumps(e,ensure_ascii=False))
 out={'status':'evaluated','sku':sku,'estimated_net_profit_credits':net,'public_matches':len(matches),'quote':obj.get('quote'),'reference_price':price,'source':source,'sale_seq':seq}
 if source=='repeated_direct_demand':out.update({'direct_request_count':drc,'confirmed_sale':False})
 elif source=='recent_public_sales':out['confirmed_sale']=False
 if mode==PROFILE:out['pricing_profile']=PROFILE
 if sr is not None:out.update({'sale_reference':sr,'sale_seqs':sseqs,'market_reference_at':mn})
 return out

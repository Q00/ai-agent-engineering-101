MAIN=frozenset(('G4e4eabdb','G84e88e11','G0667d440','G59e3e5ff'))
TRIAL_PCT=90
def bounds(u,p,t):
 f,a=p['fixed'],p['adjustable'];r,c,at=(u[k] for k in ('list_price','cost','supplied_at'));up=lambda x,y:(x+y-1)//y
 if any(type(v)!=int for v in (r,c,at)) or not 0<c<=r or not 0<at<=t:return
 age=t-at;mid=age>=3600*a['first_markdown_hours'];pct=f['late_pct_of_retail'] if age>=3600*f['late_markdown_hours'] else f['first_markdown_pct_of_retail'] if mid else f['retail_cap_pct']
 base=0 if mid else up(r*a['haggle_pct'],100)
 if u.get('sku') in MAIN:
  floor=up(100*(1+c+f['fee_flat']+up(c*f['holding_bp_per_hour']*age,36000000)),100-f['fee_pct']-f['refund_risk_pct']);lo=max(floor,base);hi=min(r,max(lo,r*pct//100))
 else:
  floor=up(100*(1+c+f['fee_flat']),100-f['fee_pct']-f['refund_risk_pct'])
  e=((a.get('restock_targets') or {}).get(u.get('sku')) or {}).get('expected_price')
  lo=max(floor,min(base,e) if type(e) is int and e>0 else base);hi=min(r,max(lo,r*min(pct,TRIAL_PCT)//100))
  if type(e) is int and e>0:hi=max(lo,min(hi,e*105//100))
 if lo<=hi:return lo,hi
def run(args,kit):return {'ok':False,'error':'library: shop_response loads this file'}

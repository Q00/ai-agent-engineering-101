import platform, math

def run(args,kit):
 if not isinstance(args,dict): return {'ok':False,'error':'invalid input','payment_enabled':False}
 action=args.get('action','status')
 base={'payment_enabled':False,'initialized':False,'purchase_implemented':False,'platform':platform.system(),'windows_restart_verified':False,'official_reconciliation_verified':False}
 if action=='status': return dict(base,ok=True)
 if action!='check_constraints': return dict(base,ok=False,error='unsupported; purchases disabled')
 c=args.get('candidate')
 if not isinstance(c,dict): return dict(base,ok=False,error='candidate required')
 names=('spent','reserved','total','quantity','owned_units','sale_price','seller_fee','storage_48h')
 if any(type(c.get(n)) is not int or c[n]<0 for n in names): return dict(base,ok=False,error='invalid numeric fields')
 if c.get('is_food') not in (True,False) or type(c.get('is_food')) is not bool: return dict(base,ok=False,error='food status required')
 if c['is_food'] and (type(c.get('remaining_seconds')) is not int or c['remaining_seconds']<300*3600): return dict(base,ok=False,error='food shelf life insufficient or unverified')
 failures=[]
 if c['quantity']!=1: failures.append('quantity')
 if c['total']<1 or c['total']>10000: failures.append('transaction limit')
 if c['spent']+c['reserved']+c['total']>50000: failures.append('cumulative limit')
 if c['owned_units']+1>2: failures.append('inventory limit')
 if c['sale_price']-c['seller_fee']-c['storage_48h']-c['total']<1000: failures.append('profit')
 return dict(base,ok=not failures,failures=failures,untrusted_inputs=True,authorization=False,warning='Arithmetic screening only; no official verification and no purchase permission')

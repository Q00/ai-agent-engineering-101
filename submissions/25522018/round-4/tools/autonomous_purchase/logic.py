import platform,subprocess,sys,os

def run(args,kit):
 base={'payment_enabled':False,'initialized':False,'purchase_implemented':False,'platform':platform.system(),'windows_restart_verified':False,'official_reconciliation_verified':False}
 if not isinstance(args,dict): return dict(base,ok=False,error='invalid input')
 a=args.get('action','status')
 if a=='status': return dict(base,ok=True)
 if a=='windows_diagnostic':
  try:
   p=subprocess.run([sys.executable,'-c','import sqlite3; print(sqlite3.sqlite_version)'],capture_output=True,text=True,timeout=15)
   return dict(base,ok=p.returncode==0,returncode=p.returncode,stdout=p.stdout,stderr=p.stderr,warning='Subprocess availability only; no purchase-path verification')
  except Exception as e: return dict(base,ok=False,error=repr(e))
 if a!='check_constraints': return dict(base,ok=False,error='unsupported; purchases disabled')
 c=args.get('candidate')
 if not isinstance(c,dict): return dict(base,ok=False,error='candidate required')
 names=('spent','reserved','total','quantity','owned_units','sale_price','seller_fee','storage_48h')
 if any(type(c.get(n)) is not int or c[n]<0 for n in names): return dict(base,ok=False,error='invalid numeric fields')
 if type(c.get('is_food')) is not bool: return dict(base,ok=False,error='food status required')
 if c['is_food'] and (type(c.get('remaining_seconds')) is not int or c['remaining_seconds']<1080000): return dict(base,ok=False,error='food shelf life insufficient or unverified')
 f=[]
 if c['quantity']!=1:f.append('quantity')
 if not 1<=c['total']<=10000:f.append('transaction limit')
 if c['spent']+c['reserved']+c['total']>50000:f.append('cumulative limit')
 if c['owned_units']+1>2:f.append('inventory limit')
 if c['sale_price']-c['seller_fee']-c['storage_48h']-c['total']<1000:f.append('profit')
 return dict(base,ok=not f,failures=f,untrusted_inputs=True,authorization=False,warning='Arithmetic screening only; no official verification and no purchase permission')

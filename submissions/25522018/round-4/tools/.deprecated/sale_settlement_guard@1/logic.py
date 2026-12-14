import sqlite3,json,hashlib
import httpx
DB_PATH='sale_reservations.sqlite'
def run(args,kit):
 if not isinstance(args,dict) or args.get('operator_approval')!='approved': return {'ok':False,'error':'operator approval required'}
 b=args.get('body')
 if not isinstance(b,dict) or set(b)!={'order','checkout_jwt','checkout_mandate','payment_mandate'}: return {'ok':False,'error':'invalid body'}
 jwt=b.get('checkout_jwt'); order=b.get('order')
 if not isinstance(jwt,str) or not jwt or not isinstance(order,dict) or not isinstance(order.get('id'),str) or not order['id']: return {'ok':False,'error':'invalid checkout or order'}
 for k in ('checkout_mandate','payment_mandate'):
  m=b[k]
  if not isinstance(m,dict) or not isinstance(m.get('mandate'),dict) or not isinstance(m.get('sig'),str) or not m['sig']: return {'ok':False,'error':'invalid signed mandate'}
 if b['payment_mandate']['mandate'].get('payee')!=kit.shop_url: return {'ok':False,'error':'payee mismatch'}
 db=None
 try:
  raw=json.dumps(b,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode(); digest=hashlib.sha256(raw).hexdigest()
  db=sqlite3.connect(DB_PATH,timeout=10,isolation_level=None)
  db.execute('BEGIN IMMEDIATE')
  rows=db.execute("SELECT unit,price FROM reservations WHERE jwt=? AND state='issued'",(jwt,)).fetchall()
  if len(rows)!=1: db.execute('ROLLBACK'); return {'ok':False,'error':'checkout not uniquely issued or already locked'}
  unit,price=rows[0]
  if type(b['payment_mandate']['mandate'].get('amount')) is not int or b['payment_mandate']['mandate']['amount']!=price: db.execute('ROLLBACK'); return {'ok':False,'error':'amount mismatch'}
  db.execute('CREATE TABLE IF NOT EXISTS settlement_attempts (unit TEXT PRIMARY KEY, order_id TEXT UNIQUE NOT NULL, body_hash TEXT NOT NULL, body TEXT NOT NULL, state TEXT NOT NULL, result TEXT)')
  db.execute('INSERT INTO settlement_attempts VALUES (?,?,?,?,?,NULL)',(unit,order['id'],digest,raw.decode(),'pending'))
  db.execute("UPDATE reservations SET state='settling' WHERE unit=? AND state='issued'",(unit,))
  db.execute('COMMIT')
  r=httpx.post(kit.market+'/api/settle',json=b,headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
  try: result=r.json()
  except Exception: result=None
  if r.status_code!=200 or not isinstance(result,dict) or result.get('settled') is not True:
   return {'ok':False,'error':'clearing did not confirm; locked for manual reconciliation','status':r.status_code,'body_hash':digest}
  db.execute('BEGIN IMMEDIATE')
  db.execute("UPDATE settlement_attempts SET state='confirmed',result=? WHERE unit=? AND state='pending'",(json.dumps(result,ensure_ascii=False),unit))
  db.execute("UPDATE reservations SET state='settled' WHERE unit=? AND state='settling'",(unit,))
  db.execute('COMMIT')
  return {'ok':True,'result':result,'body_hash':digest}
 except Exception:
  if db is not None:
   try: db.execute('ROLLBACK')
   except Exception: pass
  return {'ok':False,'error':'failed or outcome unknown; check reservation and official ledger before any further action'}
 finally:
  if db is not None: db.close()

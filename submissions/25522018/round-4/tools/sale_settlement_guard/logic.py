import sqlite3,json,hashlib,base64
import httpx
DB_PATH='sale_reservations.sqlite'
def check(b,unit,sku,price,shop):
 try:
  if not isinstance(b,dict) or set(b)!={'order','checkout_jwt','checkout_mandate','payment_mandate'}:return False
  jwt=b['checkout_jwt']; parts=jwt.split('.')
  if len(parts)!=3 or not all(parts):return False
  payload=json.loads(base64.urlsafe_b64decode(parts[1]+'='*(-len(parts[1])%4)))
  if payload.get('shop_url')!=shop or payload.get('currency')!='credits' or payload.get('unit')!=unit or payload.get('item')!=sku or type(payload.get('price')) is not int or payload['price']!=price or price<214 or not all(isinstance(payload.get(k),str) and payload[k] for k in ('id','shop','item','task','unit')):return False
  order=b['order']; oid=order['id']
  if not isinstance(oid,str) or not oid:return False
  cm=b['checkout_mandate'];pm=b['payment_mandate']
  if not all(isinstance(m,dict) and isinstance(m.get('mandate'),dict) and isinstance(m.get('sig'),str) and m['sig'] for m in (cm,pm)):return False
  oc=order['mandates']['checkout']['mandate'];op=order['mandates']['payment']['mandate']
  if not isinstance(oc,dict) or not isinstance(op,dict):return False
  canon=lambda x:json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
  h=base64.urlsafe_b64encode(hashlib.sha256(jwt.encode()).digest()).decode().rstrip('=')
  c=cm['mandate'];p=pm['mandate']
  if c.get('vct')!='mandate.checkout.1' or c.get('order')!=oid or c.get('open_mandate')!=hashlib.sha256(canon(oc)).hexdigest() or c.get('checkout_jwt')!=jwt or c.get('checkout_hash')!=h:return False
  if p.get('vct')!='mandate.payment.1' or p.get('order')!=oid or p.get('open_mandate')!=hashlib.sha256(canon(op)).hexdigest() or p.get('payee')!=shop or type(p.get('amount')) is not int or p['amount']!=price or p.get('currency')!='credits' or p.get('checkout_hash')!=h:return False
  def valid(t):
   return isinstance(t,str) and len(t)==66 and t.startswith('0x') and all(x in '0123456789abcdefABCDEF' for x in t[2:])
  return valid(p.get('tx_hash')) and valid(p.get('fee_tx_hash')) and p['tx_hash'].lower()!=p['fee_tx_hash'].lower()
 except Exception:return False

def run(args,kit):
 if not isinstance(args,dict) or args.get('operator_approval')!='approved':return {'ok':False,'error':'operator approval required'}
 b=args.get('body');db=None
 try:
  if not isinstance(b,dict) or not isinstance(b.get('checkout_jwt'),str):raise ValueError('invalid body')
  raw=json.dumps(b,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode();digest=hashlib.sha256(raw).hexdigest()
  db=sqlite3.connect(DB_PATH,timeout=10,isolation_level=None);db.execute('PRAGMA synchronous=FULL');db.execute('BEGIN IMMEDIATE')
  rows=db.execute("SELECT unit,sku,price FROM reservations WHERE jwt=? AND state='issued'",(b['checkout_jwt'],)).fetchall()
  if len(rows)!=1 or not check(b,*rows[0],kit.shop_url):db.execute('ROLLBACK');return {'ok':False,'error':'issued checkout or structural binding invalid'}
  unit,sku,price=rows[0];oid=b['order']['id']
  db.execute('CREATE TABLE IF NOT EXISTS settlement_attempts (unit TEXT PRIMARY KEY, order_id TEXT UNIQUE NOT NULL, body_hash TEXT NOT NULL, body TEXT NOT NULL, state TEXT NOT NULL, result TEXT)')
  db.execute('INSERT INTO settlement_attempts VALUES (?,?,?,?,?,NULL)',(unit,oid,digest,raw.decode(),'pending'))
  if db.execute("UPDATE reservations SET state='settling' WHERE unit=? AND state='issued'",(unit,)).rowcount!=1:raise ValueError('state changed')
  db.execute('COMMIT')
  r=httpx.post(kit.market+'/api/settle',json=b,headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
  try:result=r.json()
  except Exception:result=None
  if r.status_code!=200 or not isinstance(result,dict) or result.get('settled') is not True:return {'ok':False,'error':'clearing did not confirm; locked for manual reconciliation','status':r.status_code,'body_hash':digest}
  db.execute('BEGIN IMMEDIATE');db.execute("UPDATE settlement_attempts SET state='confirmed',result=? WHERE unit=? AND state='pending'",(json.dumps(result,ensure_ascii=False),unit));db.execute("UPDATE reservations SET state='settled' WHERE unit=? AND state='settling'",(unit,));db.execute('COMMIT')
  return {'ok':True,'result':result,'body_hash':digest}
 except Exception:
  if db:
   try:db.execute('ROLLBACK')
   except Exception:pass
  return {'ok':False,'error':'failed or outcome unknown; reconcile before further action'}
 finally:
  if db:db.close()

import sqlite3,time,uuid,datetime,math
import httpx
DB_PATH='sale_reservations.sqlite'
def run(args,kit):
    if not isinstance(args,dict) or args.get('action') not in ('status','issue'): return {'ok':False,'error':'invalid action'}
    action=args['action']
    if action=='issue':
        unit=args.get('unit'); sku=args.get('sku'); price=args.get('price')
        if args.get('operator_approval')!='approved': return {'ok':False,'error':'operator approval required'}
        if not isinstance(unit,str) or not unit.strip() or not isinstance(sku,str) or not sku.strip() or isinstance(price,bool) or not isinstance(price,int) or price<214: return {'ok':False,'error':'invalid unit, SKU or price'}
    db=None
    try:
        db=sqlite3.connect(DB_PATH,timeout=10,isolation_level=None)
        db.execute('CREATE TABLE IF NOT EXISTS reservations (unit TEXT PRIMARY KEY, sku TEXT NOT NULL, price INTEGER NOT NULL, state TEXT NOT NULL, jwt TEXT)')
        if action=='status':
            rows=db.execute('SELECT unit,sku,price,state FROM reservations ORDER BY unit').fetchall()
            return {'ok':True,'reservations':[dict(zip(('unit','sku','price','state'),r)) for r in rows]}
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT sku,price,state,jwt FROM reservations WHERE unit=?',(unit,)).fetchone()
        if row:
            db.execute('ROLLBACK')
            if row[0]==sku and row[1]==price and row[2]=='issued' and row[3]: return {'ok':True,'checkout_jwt':row[3],'reused':True}
            return {'ok':False,'error':'unit reserved or outcome uncertain; reconciliation required'}
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); data=r.json()
        units=data.get('units') if isinstance(data,dict) else None
        if not isinstance(units,list): raise ValueError('invalid inventory')
        matches=[u for u in units if isinstance(u,dict) and u.get('unit')==unit]
        if len(matches)!=1: raise ValueError('unit not uniquely owned')
        u=matches[0]
        if u.get('sku')!=sku or 'expires_at' not in u: raise ValueError('SKU or expiry unverified')
        exp=u['expires_at']
        if exp is None:
            if u.get('kind')!='goods': raise ValueError('expiry unverified')
        else:
            if isinstance(exp,bool): raise ValueError('invalid expiry')
            try: t=float(exp)
            except (TypeError,ValueError):
                if not isinstance(exp,str): raise ValueError('invalid expiry')
                d=datetime.datetime.fromisoformat(exp.replace('Z','+00:00'))
                if d.tzinfo is None: raise ValueError('timezone required')
                t=d.timestamp()
            if not math.isfinite(t) or t<=time.time(): raise ValueError('expired')
        db.execute('INSERT INTO reservations VALUES (?,?,?,?,NULL)',(unit,sku,price,'pending'))
        db.execute('COMMIT')
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit}
        if u.get('cert') is not None: payload['cert']=u['cert']
        token=kit.sign_jwt(payload,'shop')
        if not isinstance(token,str) or not token: raise ValueError('signing failed')
        db.execute('BEGIN IMMEDIATE')
        changed=db.execute("UPDATE reservations SET state='issued',jwt=? WHERE unit=? AND state='pending'",(token,unit)).rowcount
        if changed!=1: raise ValueError('reservation changed')
        db.execute('COMMIT')
        return {'ok':True,'checkout_jwt':token,'reused':False,'notice':'No settlement or payment confirmed. Reservation remains locked.'}
    except Exception:
        if db is not None:
            try: db.execute('ROLLBACK')
            except Exception: pass
        return {'ok':False,'error':'verification, reservation or signing failed; check status before proceeding'}
    finally:
        if db is not None: db.close()

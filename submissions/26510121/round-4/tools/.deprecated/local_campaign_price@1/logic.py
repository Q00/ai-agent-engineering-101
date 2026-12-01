import sqlite3, os, time

def run(args, kit):
    p='.runtime/local_campaign_prices.sqlite'; os.makedirs('.runtime',exist_ok=True)
    c=sqlite3.connect(p); c.execute('CREATE TABLE IF NOT EXISTS prices(id INTEGER PRIMARY KEY, epoch INTEGER, sku TEXT, unit TEXT, price INTEGER, cost INTEGER, fee INTEGER, now INTEGER, valid_until INTEGER, UNIQUE(epoch,sku,unit))')
    op=args.get('op'); epoch=int(args.get('epoch',0)); sku=args.get('sku'); now=int(args.get('now',int(time.time())))
    if op=='register':
        if not sku or int(args.get('price',0))<=0 or int(args.get('valid_until',0))<=now: return {'ok':False,'error':'invalid_campaign'}
        c.execute('INSERT OR REPLACE INTO prices(epoch,sku,unit,price,cost,fee,now,valid_until) VALUES(?,?,?,?,?,?,?,?)',(epoch,sku,args.get('unit'),int(args['price']),int(args.get('cost',0)),int(args.get('fee',0)),now,int(args['valid_until'])))
        c.commit(); return {'ok':True,'epoch':epoch,'sku':sku,'unit':args.get('unit'),'price':int(args['price']),'valid_until':int(args['valid_until'])}
    if op=='get':
        r=c.execute('SELECT epoch,sku,unit,price,cost,fee,now,valid_until FROM prices WHERE epoch=? AND sku=? AND unit=?',(epoch,sku,args.get('unit'))).fetchone()
        if not r or now>r[7]: return {'ok':False,'error':'not_found_or_expired'}
        return {'ok':True,'epoch':r[0],'sku':r[1],'unit':r[2],'price':r[3],'cost':r[4],'fee':r[5],'now':now,'valid_until':r[7]}
    return {'ok':False,'error':'bad_op'}

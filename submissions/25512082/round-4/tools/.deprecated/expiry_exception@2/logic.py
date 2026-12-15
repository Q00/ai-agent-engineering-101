import json,time,uuid,os,fcntl,datetime,httpx
R={'u-da07b5d120c1':('G17d416cc',9000,482146,8977,205146,26878,'2026-12-01T01:33:24+09:00'),'u-f45dafccf102':('G3b1047ec',13900,721254,14067,205254,27100,'2026-12-01T03:24:35+09:00')}
LIMIT=1203400

def check(a,inv,offers,archive,evidence,chain,now):
 u=a.get('unit'); r=R.get(u)
 if not r:return {'error':'unit'}
 sku,price,cap,cost,gas,ledger,deadline=r
 if a.get('sku')!=sku or a.get('grade')!='C' or type(a.get('price')) is not int or a['price']!=price:return {'error':'terms'}
 if type(a.get('budget')) is not int or a['budget']<price or type(a.get('quantity')) is not int or a['quantity']!=1 or a.get('confirmed') is not True:return {'error':'request'}
 if now>=datetime.datetime.fromisoformat(deadline).timestamp():return {'error':'deadline'}
 if not isinstance(offers,dict) or not isinstance(archive,dict):return {'error':'state'}
 if u in offers or u in archive:return {'error':'reserved or consumed'}
 if sum(x[2] for k,x in R.items() if k in offers or k in archive)+cap>LIMIT:return {'error':'limit'}
 if not isinstance(chain,dict) or chain.get('market_fee_bps')!=100 or chain.get('network_fee_credits')!=420 or chain.get('credit_wei')!=10**15:return {'error':'chain fees changed'}
 if not isinstance(evidence,dict) or not isinstance(evidence.get('units'),dict):return {'error':'evidence'}
 e=evidence['units'].get(u)
 if not isinstance(e,dict):return {'error':'evidence unit'}
 expected={'sku':sku,'supply_ledger':ledger,'paid_total_credits':cost,'inventory_cost_credits':cost,'storage_at_supply_credits':0,'forum_fees_credits':0,'gas_milli':gas,'gas_wei':gas*10**12,'agreement_price':price,'loss_cap_milli':cap,'kind':'food','cutoff_unix':int(datetime.datetime.fromisoformat(deadline).timestamp())}
 if any(type(e.get(k)) is not type(v) or e.get(k)!=v for k,v in expected.items()):return {'error':'evidence changed'}
 tx=e.get('tx_hash')
 if not isinstance(tx,str) or len(tx)!=66 or not tx.startswith('0x'):
  return {'error':'evidence tx'}
 try:int(tx[2:],16)
 except ValueError:return {'error':'evidence tx'}
 rows=inv.get('units') if isinstance(inv,dict) else None
 if not isinstance(rows,list):return {'error':'inventory'}
 rows=[x for x in rows if isinstance(x,dict) and x.get('unit')==u]
 if len(rows)!=1:return {'error':'inventory unit'}
 row=rows[0]
 if row.get('sku')!=sku or row.get('grade')!='C' or row.get('kind')!='food' or type(row.get('cost')) is not int or row['cost']!=cost or not row.get('cert') or not isinstance(row.get('supplied_at'),(int,float)):
  return {'error':'inventory facts'}
 exp=row.get('expires_at')
 if isinstance(exp,bool) or not isinstance(exp,(int,float)) or now>=exp-3600:return {'error':'expiry cutoff'}
 fee=price*chain['market_fee_bps']//10000+chain['network_fee_credits']//2
 loss=(cost+fee-price)*1000+gas
 if loss>cap:return {'error':'loss'}
 return {'row':row,'loss_milli':loss}

def issue(a,kit,inv,offers,archive,evidence,chain,now,persist):
 out=check(a,inv,offers,archive,evidence,chain,now)
 if 'error' in out:return out
 unit=a['unit']; ident=str(uuid.uuid4()); row=out['row']
 payload={'id':ident,'shop':kit.name,'shop_url':kit.shop_url,'item':a['sku'],'price':a['price'],'task':ident,'currency':'credits','iat':int(now),'unit':unit,'cert':row['cert'],'claim':'C','warranty_hours':0}
 offers[unit]=int(now)
 if persist:
  try:
   with open('offers.json.tmp','w',encoding='utf-8') as f:
    json.dump(offers,f); f.flush(); os.fsync(f.fileno())
   os.replace('offers.json.tmp','offers.json')
  except Exception:return {'error':'reservation commit uncertain; do not retry'}
 try:jwt=kit.sign_jwt(payload,'shop')
 except Exception:return {'error':'signing uncertain; reservation retained; do not retry'}
 return {'checkout_jwt':jwt,'payload':payload,'loss_milli':out['loss_milli'],'reservation':'indefinite'}

def run(args,kit):
 if not kit.testing:return {'error':'operational review required; issuance disabled'}
 m=args['_mock']
 return issue(args,kit,m.get('inventory'),m.get('offers'),m.get('archive'),m.get('evidence'),m.get('chain'),m['now'],False)

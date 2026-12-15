import json,time,uuid,os,fcntl,datetime,httpx

RULES={'u-da07b5d120c1':('G17d416cc',9000,482146,'2026-12-01T01:33:24+09:00'),'u-f45dafccf102':('G3b1047ec',13900,721254,'2026-12-01T03:24:35+09:00')}
LIMIT=1203400

def check(a,inv,offers,archive,now):
 unit=a.get('unit'); rule=RULES.get(unit)
 if not rule: return {'error':'unit'}
 sku,price,loss,deadline=rule
 if a.get('sku')!=sku: return {'error':'sku'}
 if a.get('grade')!='C': return {'error':'grade'}
 if type(a.get('price')) is not int or a['price']!=price: return {'error':'price'}
 if type(a.get('budget')) is not int or a['budget']<price: return {'error':'budget'}
 if a.get('confirmed') is not True: return {'error':'confirmation'}
 if type(a.get('quantity')) is not int or a['quantity']!=1: return {'error':'quantity'}
 if now>=datetime.datetime.fromisoformat(deadline).timestamp(): return {'error':'deadline'}
 if not isinstance(offers,dict) or not isinstance(archive,dict): return {'error':'state'}
 if unit in offers or unit in archive: return {'error':'reserved or consumed'}
 consumed=sum(r[2] for u,r in RULES.items() if u in offers or u in archive)
 if consumed+loss>LIMIT: return {'error':'limit'}
 rows=inv.get('units') if isinstance(inv,dict) else None
 if not isinstance(rows,list): return {'error':'inventory'}
 rows=[x for x in rows if x.get('unit')==unit and x.get('sku')==sku and x.get('grade')=='C']
 if len(rows)!=1 or not rows[0].get('cert'): return {'error':'inventory'}
 exp=rows[0].get('expires_at')
 if exp is not None and (not isinstance(exp,(int,float)) or exp<=now): return {'error':'inventory expiry'}
 return {'row':rows[0],'loss_milli':loss}

def issue(a,kit,inv,offers,archive,now,persist):
 result=check(a,inv,offers,archive,now)
 if 'error' in result: return result
 row=result['row']; unit=a['unit']; ident=str(uuid.uuid4())
 payload={'id':ident,'shop':kit.name,'shop_url':kit.shop_url,'item':a['sku'],'price':a['price'],'task':ident,'currency':'credits','iat':int(now),'unit':unit,'cert':row['cert'],'claim':'C','warranty_hours':0}
 offers[unit]=int(now)
 if persist:
  try:
   with open('offers.json.tmp','w',encoding='utf-8') as f:
    json.dump(offers,f); f.flush(); os.fsync(f.fileno())
   os.replace('offers.json.tmp','offers.json')
  except Exception:
   return {'error':'reservation commit uncertain; do not retry'}
 try: jwt=kit.sign_jwt(payload,'shop')
 except Exception: return {'error':'signing uncertain; reservation retained; do not retry'}
 return {'checkout_jwt':jwt,'payload':payload,'loss_milli':result['loss_milli'],'reservation':'indefinite'}

def run(args,kit):
 if kit.testing:
  m=args['_mock']; return issue(args,kit,m['inventory'],m['offers'],m['archive'],m['now'],False)
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20); r.raise_for_status(); inv=r.json()
 with open('offers.json.lock','a+',encoding='utf-8') as lock:
  fcntl.flock(lock.fileno(),fcntl.LOCK_EX)
  try:
   try:
    with open('offers.json',encoding='utf-8') as f: offers=json.load(f)
   except FileNotFoundError: offers={}
   try:
    with open('offers.archive.json',encoding='utf-8') as f: archive=json.load(f)
   except FileNotFoundError: archive={}
   return issue(args,kit,inv,offers,archive,time.time(),True)
  finally: fcntl.flock(lock.fileno(),fcntl.LOCK_UN)

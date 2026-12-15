import hashlib,re
import httpx
BASE='https://market.ourolabs.ai/api/ledger/sealed'

def run(a,k):
 ids=a.get('orders');
 if not isinstance(ids,list) or not 1<=len(ids)<=8 or any(not isinstance(i,str) or not re.fullmatch(r'o-[0-9a-f]{12}',i) for i in ids):return {'ok':False,'error':'invalid_orders'}
 out=[]
 with httpx.Client(timeout=2.5,follow_redirects=False) as c:
  for i in dict.fromkeys(ids):
   try:
    if k.testing:
     d={'order':i,'shop':k.shop_url,'sku':'G12345678','name':'시험 품목','buyer':'비공개'};z={'data':d,'salt':'test','kind':'settle','sealed':hashlib.sha256(b'test'+k.canon(d)).hexdigest()}
    else:
     r=c.get(BASE,params={'order':i},headers={'authorization':'Bearer '+k.token('shop')});r.raise_for_status();z=r.json();d=z['data']
    if z['kind']!='settle' or d['order']!=i or d['shop'].rstrip('/')!=k.shop_url.rstrip('/') or hashlib.sha256(z['salt'].encode()+k.canon(d)).hexdigest()!=z['sealed'] or not re.fullmatch(r'G[0-9a-f]{8}',d['sku']):raise ValueError()
    out.append({'order':i,'sku':d['sku'],'name':d['name']})
   except (httpx.HTTPError,KeyError,ValueError,TypeError,AttributeError):out.append({'order':i,'error':'unverified'})
 return {'ok':True,'items':out}
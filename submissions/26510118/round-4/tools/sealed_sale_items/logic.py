import hashlib,re
import httpx
BASE='https://market.ourolabs.ai/api/ledger/sealed'
CARD='/.well-known/agent-card.json'
def extract(rows,i,k):
 s=k.shop_url.rstrip('/').removesuffix(CARD);out=None
 if not isinstance(rows,list):raise ValueError()
 for z in rows:
  if z['kind']!='settle':continue
  d=z['data']
  if out or d['order']!=i or d['shop'].rstrip('/') not in {s,s+CARD} or hashlib.sha256(z['salt'].encode()+k.canon(d)).hexdigest()!=z['sealed'] or not re.fullmatch(r'G[0-9a-f]{8}',d['sku']) or not isinstance(d['name'],str):raise ValueError()
  out={'order':i,'sku':d['sku'],'name':d['name']}
 return out or {'order':i,'error':'settlement_not_found'}
def run(a,k):
 ids=a.get('orders')
 if not isinstance(ids,list) or not 1<=len(ids)<=8 or any(not isinstance(i,str) or not re.fullmatch(r'o-[0-9a-f]{12}',i) for i in ids):return {'ok':False,'error':'invalid_orders'}
 out=[]
 with httpx.Client(timeout=2.5,follow_redirects=False) as c:
  for i in dict.fromkeys(ids):
   try:
    if k.testing:
     d={'order':i,'shop':k.shop_url.rstrip('/').removesuffix(CARD)+CARD,'sku':'G12345678','name':'시험 품목','buyer':'비공개'}
     rows=[{'kind':'broken'},{'data':d,'salt':'test','kind':'settle','sealed':hashlib.sha256(b'test'+k.canon(d)).hexdigest()}]
     if i.endswith('0'):rows[1]['sealed']='0'*64
    else:
     r=c.get(BASE,params={'order':i},headers={'authorization':'Bearer '+k.token('shop')});r.raise_for_status();rows=r.json()
    out.append(extract(rows,i,k))
   except httpx.HTTPStatusError as e:out.append({'order':i,'error':'http_status','status':e.response.status_code})
   except (httpx.HTTPError,KeyError,ValueError,TypeError,AttributeError):out.append({'order':i,'error':'unverified'})
 return {'ok':True,'items':out}
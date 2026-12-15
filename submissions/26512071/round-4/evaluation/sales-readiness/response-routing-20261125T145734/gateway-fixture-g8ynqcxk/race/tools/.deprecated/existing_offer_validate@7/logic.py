import json,base64,urllib.request,hashlib
SH='e783887ce8c6e9437062b02a26f6bd31e1158d7ac90d97e395cb717d6e18e0ad'
JH='a6d855531926d154c9bd29b1f0e9ad834ed683fcb242b3979e1d97260c85f3a3'
def _dec(s): return base64.urlsafe_b64decode(s+'='*(-len(s)%4))
def _state():
 with open('checkout_state_v3.json','rb') as f:
  raw=f.read()
 if hashlib.sha256(raw).hexdigest()!=SH: raise ValueError('state_hash')
 return json.loads(raw.decode('utf-8'))
def _get(k,p):
 r=urllib.request.Request(k.market+p,headers={'authorization':'Bearer '+k.token('shop')})
 with urllib.request.urlopen(r,timeout=10) as z:return json.loads(z.read())
def validate(k):
 s=_state(); q=s['reservations']['q4']
 if q.get('state')!='SIGNED': raise ValueError('reservation_state')
 t=q.get('jwt') or q.get('token')
 if not isinstance(t,str) or hashlib.sha256(t.encode()).hexdigest()!=JH: raise ValueError('jwt_hash')
 a=t.split('.')
 if len(a)!=3: raise ValueError('jwt_shape')
 h=json.loads(_dec(a[0])); p=json.loads(_dec(a[1]))
 if h.get('alg')!='EIP191' or h.get('typ')!='JWT': raise ValueError('jwt_header')
 if q.get('payload')!=p: raise ValueError('payload_mismatch')
 if any([p.get('id')!='kimchyoungman',p.get('shop')!='kimchyoungman',p.get('item')!='G0026722f',p.get('unit')!='u-668328692249',p.get('task')!='q4']): raise ValueError('payload_binding')
 if p.get('price')!=4500 or p.get('currency')!='credits' or p.get('claim')!='A' or p.get('warranty_hours')!=0 or p.get('shop_url')!=k.shop_url: raise ValueError('terms_binding')
 w=p.get('cert')
 if not isinstance(w,dict) or not isinstance(w.get('cert'),dict) or not w.get('sig'): raise ValueError('cert_shape')
 from eth_account import Account
 from eth_account.messages import encode_defunct
 if Account.recover_message(encode_defunct(text=a[0]+'.'+a[1]),signature=_dec(a[2])).lower()!=k.address('shop').lower(): raise ValueError('jwt_signer')
 inv=_get(k,'/api/inventory'); us=inv.get('units',[]) if isinstance(inv,dict) else inv
 u=next((x for x in us if x.get('unit')==p['unit'] or x.get('unit_id')==p['unit']),None); c=w['cert']
 if not u or u.get('sku')!=p['item'] or u.get('list_price')!=p['price']: raise ValueError('inventory_binding')
 if u.get('grade')!=p['claim'] or c.get('grade')!=p['claim'] or u.get('cert')!=w: raise ValueError('grade_cert_binding')
 if c.get('unit')!=p['unit'] or c.get('sku')!=p['item'] or c.get('shop')!='kimchyoungman': raise ValueError('certificate_binding')
 ch=_get(k,'/api/chain')
 if not ch.get('credit_wei'): raise ValueError('credit_scale_missing')
 return {'payload':p,'jwt':t,'unit':u,'credit_wei':ch['credit_wei']}
def run(args,kit):
 if kit.testing:return {'verified':False,'price':None,'name':None}
 try:
  x=validate(kit);p=x['payload'];u=x['unit']
  return {'verified':True,'price':p['price'],'name':u.get('name') or u.get('product_name') or p['item'],'jwt':x['jwt']}
 except Exception as e:return {'verified':False,'price':None,'name':None,'reason':type(e).__name__+':'+str(e)[:80]}

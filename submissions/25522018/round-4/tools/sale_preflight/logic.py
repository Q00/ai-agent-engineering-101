import base64,hashlib,json

def run(args,kit):
 try:
  body=args['body']; expected=args['expected_checkout_jwt']; shop_url=args['shop_url']
  if not isinstance(body,dict) or set(body)!={'order','checkout_jwt','checkout_mandate','payment_mandate'}: raise ValueError('body')
  jwt=body['checkout_jwt']
  if not isinstance(expected,str) or not expected or jwt!=expected or not isinstance(shop_url,str) or not shop_url: raise ValueError('checkout binding')
  pieces=jwt.split('.')
  if len(pieces)!=3 or not all(pieces): raise ValueError('JWT format')
  payload=json.loads(base64.urlsafe_b64decode(pieces[1]+'='*(-len(pieces[1])%4)))
  if not isinstance(payload,dict) or payload.get('shop_url')!=shop_url or payload.get('currency')!='credits' or not isinstance(payload.get('price'),int) or isinstance(payload.get('price'),bool) or payload['price']<214 or not all(isinstance(payload.get(k),str) and payload[k] for k in ('id','shop','item','task','unit')): raise ValueError('checkout payload')
  order=body['order']; cm=body['checkout_mandate']; pm=body['payment_mandate']
  if not isinstance(order,dict) or not isinstance(order.get('id'),str) or not order['id']: raise ValueError('order')
  for m in (cm,pm):
   if not isinstance(m,dict) or not isinstance(m.get('mandate'),dict) or not isinstance(m.get('sig'),str) or not m['sig']: raise ValueError('mandate')
  opens=order['mandates']; oc=opens['checkout']['mandate']; op=opens['payment']['mandate']
  if not isinstance(oc,dict) or not isinstance(op,dict): raise ValueError('open mandates')
  canon=lambda x:json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode('utf-8')
  h=base64.urlsafe_b64encode(hashlib.sha256(jwt.encode('utf-8')).digest()).decode().rstrip('=')
  c=cm['mandate']; p=pm['mandate']
  if c.get('vct')!='mandate.checkout.1' or c.get('order')!=order['id'] or c.get('open_mandate')!=hashlib.sha256(canon(oc)).hexdigest() or c.get('checkout_jwt')!=jwt or c.get('checkout_hash')!=h: raise ValueError('checkout mandate binding')
  if p.get('vct')!='mandate.payment.1' or p.get('order')!=order['id'] or p.get('open_mandate')!=hashlib.sha256(canon(op)).hexdigest() or p.get('payee')!=shop_url or type(p.get('amount')) is not int or p['amount']!=payload['price'] or p.get('currency')!='credits' or p.get('checkout_hash')!=h: raise ValueError('payment mandate binding')
  tx=p.get('tx_hash'); fee=p.get('fee_tx_hash'); m=payload['price']//100
  def txvalid(x):
   if not isinstance(x,str) or len(x)!=66 or not x.startswith('0x'): return False
   try: int(x[2:],16);return True
   except ValueError: return False
  if not txvalid(tx) or (m>0 and (not txvalid(fee) or fee.lower()==tx.lower())): raise ValueError('transaction hashes')
  return {'ok':True,'order':order['id'],'unit':payload['unit'],'sku':payload['item'],'price':payload['price'],'warning':'Structural checks only: JWT ownership, buyer signatures, transaction receipts, inventory, order authenticity, authorization and settlement remain unverified.'}
 except Exception as e:
  return {'ok':False,'error':'invalid or inconsistent settlement: '+str(e)}

def test(run,kit):
 import base64,json,hashlib,copy
 enc=lambda x:base64.urlsafe_b64encode(json.dumps(x,separators=(',',':')).encode()).decode().rstrip('=')
 canon=lambda x:json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
 payload={'id':'i','shop':'s','shop_url':'https://shop','item':'sku','price':500,'task':'t','unit':'u','currency':'credits'}
 jwt=enc({'alg':'EIP191','typ':'JWT'})+'.'+enc(payload)+'.sig';h=base64.urlsafe_b64encode(hashlib.sha256(jwt.encode()).digest()).decode().rstrip('=')
 oc={'x':'한글'};op={'x':2}; order={'id':'o','mandates':{'checkout':{'mandate':oc},'payment':{'mandate':op}}}
 c={'vct':'mandate.checkout.1','order':'o','open_mandate':hashlib.sha256(canon(oc)).hexdigest(),'checkout_jwt':jwt,'checkout_hash':h}
 p={'vct':'mandate.payment.1','order':'o','open_mandate':hashlib.sha256(canon(op)).hexdigest(),'payee':'https://shop','amount':500,'currency':'credits','checkout_hash':h,'tx_hash':'0x'+'1'*64,'fee_tx_hash':'0x'+'2'*64}
 body={'order':order,'checkout_jwt':jwt,'checkout_mandate':{'mandate':c,'sig':'s'},'payment_mandate':{'mandate':p,'sig':'s'}}
 a={'body':body,'expected_checkout_jwt':jwt,'shop_url':'https://shop'}
 assert run(a,kit)['ok']
 for key,value in [('amount',501),('payee','evil'),('checkout_hash','bad'),('tx_hash','bad'),('fee_tx_hash','0x'+'1'*64),('order','bad')]:
  b=copy.deepcopy(a);b['body']['payment_mandate']['mandate'][key]=value;assert not run(b,kit)['ok']
 b=copy.deepcopy(a);b['body']['order']['mandates']['checkout']['mandate']['x']='changed';assert not run(b,kit)['ok']
 b=copy.deepcopy(a);b['expected_checkout_jwt']='other';assert not run(b,kit)['ok']
 assert not run({},kit)['ok']

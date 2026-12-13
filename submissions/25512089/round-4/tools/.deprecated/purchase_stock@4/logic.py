import json,os,time,uuid,httpx

def run(args,kit):
    skus=args.get('skus') or ['G159be1f8','G08f8a849','Gab7c8b3d']; qty=args.get('qty',1); live=bool(args.get('live',False))
    if not isinstance(skus,list) or len(skus)!=1 or not isinstance(skus[0],str) or not skus[0]: return {'error':'one_sku_required'}
    if not isinstance(qty,int) or qty<1:return {'error':'invalid_qty'}
    sku=skus[0]
    if kit.testing:q={'total':1000,'units':qty,'grade':'B','expires_in':300,'quote':'test-quote','pay':{'to':'0x'+'1'*40,'wei':'1','data':'0x00'}}; status=402
    else:
        with httpx.Client(timeout=30) as c:
            rr=c.post(kit.market.rstrip('/')+'/api/supply',json={'sku':sku,'qty':qty},headers={'authorization':'Bearer '+kit.token('shop')}); status=rr.status_code
            try:q=rr.json()
            except:q={}
    if status!=402:return {'error':'expected_402_quote','status':status,'response':q}
    total=q.get('total',q.get('total_cost')); pay=q.get('pay') or {}
    if not isinstance(total,(int,float)) or total<=0:return {'error':'invalid_total','quote':q}
    out={'mode':'quote','status':402,'sku':sku,'qty':qty,'total':total,'units':q.get('units',qty),'grade':q.get('grade'),'expiry':q.get('expires_at',q.get('expiry')),'expires_in':q.get('expires_in'),'pay':pay,'quote':q.get('quote'),'raw':q}
    if not live:return out
    a=args.get('owner_authorization'); sale=args.get('expected_sale_price')
    if not isinstance(a,dict) or a.get('approved') is not True or not a.get('id'):return {'error':'owner_authorization_required','quote':out}
    if not isinstance(sale,(int,float)) or sale-total-420<total*1.10:return {'error':'roi_below_10_percent','quote':out}
    if total>11294 or total>50000:return {'error':'budget_exceeded','quote':out}
    if not isinstance(pay.get('to'),str) or not pay.get('data') or not isinstance(pay.get('wei'),(str,int)):return {'error':'invalid_payment_details','quote':out}
    if isinstance(q.get('expires_in'),(int,float)) and q['expires_in']<=0:return {'error':'quote_expired','quote':out}
    path='purchase_attempt.json'
    if os.path.exists(path):
        try:
            old=json.load(open(path))
            if old.get('status') in ('pending','paid') and old.get('sku')==sku:return {'error':'exclusive_attempt_exists','attempt':old,'quote':out}
        except:return {'error':'uncertain_attempt_record'}
    attempt={'id':str(uuid.uuid4()),'sku':sku,'qty':qty,'quote':q.get('quote'),'created':time.time(),'status':'pending'}; json.dump(attempt,open(path,'w'),ensure_ascii=False)
    if kit.testing:return {'error':'live_disabled_in_test','attempt':attempt,'quote':out}
    tx=kit.pay(pay['to'],int(pay['wei']),pay['data'],role='shop')
    if not tx or tx in ('0x','0x'+'0'*64):return {'error':'payment_uncertain','attempt':attempt}
    with httpx.Client(timeout=30) as c:
        rr=c.post(kit.market.rstrip('/')+'/api/supply',json={'sku':sku,'qty':qty,'quote':q.get('quote'),'tx_hash':tx},headers={'authorization':'Bearer '+kit.token('shop')})
        try:res=rr.json()
        except:res={}
    if rr.status_code>=400:return {'error':'confirmation_failed','status':rr.status_code,'response':res,'tx_hash':tx}
    attempt.update(status='confirmed',tx_hash=tx);json.dump(attempt,open(path,'w'),ensure_ascii=False);return {'mode':'purchased','attempt':attempt,'confirmation':res,'quote':out}

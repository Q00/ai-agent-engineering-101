import json, os, time, httpx

def bad(e,**x):
    x.update(ok=False,error=e); return x

def run(args,kit):
    sk=args.get('skus'); qty=args.get('qty'); live=bool(args.get('live',False)); exp=args.get('expected_sale_price'); auth=args.get('owner_authorization')
    if not isinstance(sk,list) or len(sk)!=1 or not isinstance(sk[0],str): return bad('exactly one SKU required')
    if not isinstance(qty,int) or isinstance(qty,bool) or not 1<=qty<=20: return bad('invalid qty')
    sku=sk[0]
    if os.path.exists('purchase_attempt.json'):
        try:
            old=json.load(open('purchase_attempt.json',encoding='utf-8'))
            if old.get('sku')==sku and old.get('qty')==qty: return bad('exclusive purchase attempt already exists',attempt=old)
        except Exception: return bad('unreadable attempt record')
    if kit.testing:
        q={'quote':'test-quote','total':10000,'units':[{'sku':sku,'grade':'B','expires_at':'2099-01-01T00:00:00Z'}],'pay':{'to':'0x'+'1'*40,'wei':'1000000000000000000','data':'0x00'}}
    else:
        try:
            r=httpx.post(kit.market+'/api/supply',headers={'authorization':'Bearer '+kit.token('shop')},json={'sku':sku,'qty':qty},timeout=30)
        except Exception as e: return bad('quote unavailable',detail=str(e))
        if r.status_code!=402: return bad('expected HTTP 402 quote',status=r.status_code,body=r.text[:300])
        try: q=r.json()
        except Exception: return bad('invalid quote JSON')
    total=q.get('total'); units=q.get('units'); pay=q.get('pay'); quote=q.get('quote')
    if not isinstance(total,(int,float)) or not isinstance(units,list) or not pay or not quote: return bad('incomplete quote')
    rec={'status':'quoted','sku':sku,'qty':qty,'quote':quote,'total':total,'created_at':time.time()}
    json.dump(rec,open('purchase_attempt.json','w',encoding='utf-8'),ensure_ascii=False)
    if not live: return {'ok':True,'mode':'quote-only','quote':q}
    if not isinstance(exp,(int,float)) or not isinstance(auth,dict): return bad('approval and expected sale price required')
    if auth.get('approval_id') is None or auth.get('approved_sku')!=sku or auth.get('approved_qty')!=qty: return bad('separate owner approval required')
    if total>11294 or (auth.get('max_cost') is not None and total>auth['max_cost']): return bad('cost limit exceeded',total=total)
    if exp-total-420<total*0.10: return bad('net ROI below 10%')
    if not isinstance(pay.get('to'),str) or not isinstance(pay.get('wei'),str) or not isinstance(pay.get('data'),str) or not pay['data'].startswith('0x'): return bad('invalid payment details')
    if any(u.get('sku')!=sku or u.get('grade') not in ('A','B','C') or not u.get('expires_at') for u in units): return bad('invalid grade or expiry')
    if kit.testing: return {'ok':True,'mode':'live-preflight','payment_blocked':True,'quote':q}
    rec.update(status='paying',approval_id=auth['approval_id']); json.dump(rec,open('purchase_attempt.json','w'),ensure_ascii=False)
    tx=kit.pay(pay['to'],int(pay['wei']),pay['data'],role='shop')
    if not isinstance(tx,str) or not tx.startswith('0x'): return bad('uncertain payment result')
    r=httpx.post(kit.market+'/api/supply',headers={'authorization':'Bearer '+kit.token('shop')},json={'quote':quote,'tx_hash':tx},timeout=30)
    if r.status_code!=200: return bad('confirmation failed; stopping',status=r.status_code,tx_hash=tx)
    rec.update(status='confirmed',tx_hash=tx); json.dump(rec,open('purchase_attempt.json','w'),ensure_ascii=False)
    return {'ok':True,'mode':'purchased','tx_hash':tx,'confirmation':r.json()}

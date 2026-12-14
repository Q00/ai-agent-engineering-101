import json, os, time
import httpx


def run(args, kit):
    skus = args.get('skus')
    qty = args.get('qty', 1)
    live = bool(args.get('live', False))
    expected = args.get('expected_sale_price')
    approval = args.get('owner_authorization')
    if not isinstance(skus, list) or len(skus) != 1 or not isinstance(skus[0], str):
        return {'ok': False, 'error': 'exactly one SKU is required'}
    if not isinstance(qty, int) or qty < 1 or qty > 20:
        return {'ok': False, 'error': 'qty must be 1..20'}
    if live and (not isinstance(expected, (int, float)) or expected <= 0):
        return {'ok': False, 'error': 'expected_sale_price required for live purchase'}
    if kit.testing:
        quote = {'quote':'test-q','total':10000,'goods':10000,'storage':0,
                 'pay':{'to':'0x'+'1'*40,'wei':'0x1','data':'0x'},
                 'units':[{'sku':skus[0],'grade':'B','expires_at':'2099-01-01'}],
                 'expires_in':120}
    else:
        h={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'}
        r=httpx.post(kit.market+'/api/supply',json={'sku':skus[0],'qty':qty},headers=h,timeout=30)
        if r.status_code != 402:
            return {'ok':False,'error':'supply quote failed','status':r.status_code,'body':r.text[:1000]}
        quote=r.json()
    total=quote.get('total')
    pay=quote.get('pay') or {}
    units=quote.get('units') or []
    if not isinstance(total,(int,float)) or total <= 0 or total > 11294:
        return {'ok':False,'error':'quote total exceeds budget or is invalid','quote':quote}
    if len(units) != qty:
        return {'ok':False,'error':'unit count mismatch','quote':quote}
    for u in units:
        if u.get('kind') == 'goods':
            return {'ok':False,'error':'non-food item rejected','unit':u}
        if u.get('grade') not in ('A','B','C') or not u.get('expires_at'):
            return {'ok':False,'error':'invalid grade or expiry','unit':u}
    result={'ok':True,'mode':'quote','quote':quote,'total':total,'units':units}
    if not live:
        return result
    if not isinstance(approval,dict) or approval.get('approved') is not True or approval.get('sku') != skus[0] or approval.get('qty') != qty:
        return {'ok':False,'error':'separate owner approval required','quote':quote}
    if not isinstance(expected,(int,float)) or expected*qty < total + 420 or (expected*qty-(total+420))/(total+420) < 0.10:
        return {'ok':False,'error':'net ROI below 10 percent after reserve','quote':quote}
    if not pay.get('to') or not pay.get('wei') or not isinstance(pay.get('data'),str) or not pay['data'].startswith('0x'):
        return {'ok':False,'error':'invalid payment details','quote':quote}
    if os.path.exists('purchase_attempt.json'):
        return {'ok':False,'error':'exclusive purchase attempt already exists'}
    with open('purchase_attempt.json','w') as f:
        json.dump({'sku':skus[0],'qty':qty,'quote':quote.get('quote'),'started':time.time()},f)
    if kit.testing:
        return {'ok':False,'error':'test mode blocks live payment'}
    try:
        tx=kit.pay(pay['to'],int(pay['wei'],16),pay['data'],'shop')
        h={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'}
        r=httpx.post(kit.market+'/api/supply',json={'quote':quote.get('quote'),'tx_hash':tx},headers=h,timeout=30)
        if r.status_code >= 300:
            return {'ok':False,'error':'confirmation uncertain; stopped','status':r.status_code,'tx_hash':tx}
        return {'ok':True,'mode':'purchased','tx_hash':tx,'confirmation':r.json()}
    except Exception as e:
        return {'ok':False,'error':'payment or confirmation uncertain; stopped','detail':str(e)}

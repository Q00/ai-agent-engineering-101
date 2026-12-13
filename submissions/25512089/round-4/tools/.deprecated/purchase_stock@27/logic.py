import json
import httpx

def run(args, kit):
    skus=args.get('skus'); qty=args.get('qty'); live=bool(args.get('live',False))
    if not isinstance(skus,list) or len(skus)!=1 or not isinstance(skus[0],str) or not skus[0]:
        return {'ok':False,'error':'skus는 SKU 1개를 담은 배열이어야 합니다'}
    if not isinstance(qty,int) or isinstance(qty,bool) or qty<1 or qty>20:
        return {'ok':False,'error':'qty는 1~20의 정수여야 합니다'}
    sku=skus[0]
    if kit.testing and not live:
        return {'ok':True,'live':False,'status':402,'quote':{'quote':'test-quote','total':1000,'pay':{'to':'0x0','wei':'0','data':'0x'},'units':[]}}
    headers={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'}
    url=kit.market+'/api/supply'
    with httpx.Client(timeout=30) as c: r=c.post(url,json={'sku':sku,'qty':qty},headers=headers)
    try: body=r.json()
    except Exception: body={'raw':r.text}
    if r.status_code not in (200,201,402): return {'ok':False,'error':'도매 견적 실패','status':r.status_code,'response':body}
    if not live: return {'ok':True,'live':False,'status':r.status_code,'quote':body}
    auth=args.get('owner_authorization')
    if isinstance(auth,str):
        try: auth=json.loads(auth)
        except Exception: return {'ok':False,'error':'owner_authorization JSON이 올바르지 않습니다'}
    if not isinstance(auth,dict) or auth.get('approved') is not True or auth.get('sku')!=sku or auth.get('qty')!=qty:
        return {'ok':False,'error':'명시적 소유자 승인, SKU, 수량이 일치해야 합니다'}
    try: total=int(body['total']); max_total=int(auth['max_total']); expected=float(args['expected_sale_price'])
    except Exception: return {'ok':False,'error':'total, max_total, expected_sale_price가 유효하지 않습니다'}
    if total>max_total or expected<=total*1.10: return {'ok':False,'error':'총액 한도 또는 수익성 조건 불충족','total':total}
    pay=body.get('pay')
    if not isinstance(pay,dict) or not pay.get('to') or not pay.get('wei') or not pay.get('data'):
        return {'ok':False,'error':'견적의 결제 필드가 불완전합니다','quote':body}
    tx='0x'+'0'*64 if kit.testing else kit.pay(pay['to'],int(pay['wei']),pay['data'],role='shop')
    with httpx.Client(timeout=30) as c: q=c.post(url,json={'quote':body.get('quote'),'tx_hash':tx},headers=headers)
    try: confirmed=q.json()
    except Exception: confirmed={'raw':q.text}
    return {'ok':q.status_code in (200,201),'live':True,'status':q.status_code,'total':total,'tx_hash':tx,'result':confirmed}
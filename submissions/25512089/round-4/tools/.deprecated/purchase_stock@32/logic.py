import httpx

def run(args, kit):
    skus=args.get('skus'); qty=args.get('qty',1); live=args.get('live',False)
    if not isinstance(skus,list) or len(skus)!=1 or not isinstance(skus[0],str) or not skus[0].strip(): return {'ok':False,'error':'SKU 하나가 필요합니다.'}
    if not isinstance(qty,int) or isinstance(qty,bool) or qty<1 or qty>100: return {'ok':False,'error':'수량은 1~100 정수여야 합니다.'}
    if not isinstance(live,bool): return {'ok':False,'error':'live는 boolean이어야 합니다.'}
    if not live:
        if kit.testing: return {'ok':True,'mode':'quote','sku':skus[0],'qty':qty}
        try:
            r=httpx.post(kit.market+'/entities/wholesale/api/supply',headers={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'},json={'skus':skus,'qty':qty},timeout=30)
            try: body=r.json()
            except Exception: body={'raw':r.text}
            return {'ok':True,'mode':'quote','status':r.status_code,'response':body}
        except Exception as e: return {'ok':False,'error':str(e)}
    auth=args.get('owner_authorization'); price=args.get('expected_sale_price')
    if not isinstance(auth,dict): return {'ok':False,'error':'소유자 승인이 필요합니다.'}
    if not isinstance(price,(int,float)) or isinstance(price,bool) or price<=0: return {'ok':False,'error':'예상 판매가가 필요합니다.'}
    if kit.testing: return {'ok':True,'mode':'live-validation'}
    try:
        q=httpx.post(kit.market+'/entities/wholesale/api/supply',headers={'authorization':'Bearer '+kit.token('shop'),'content-type':'application/json'},json={'skus':skus,'qty':qty},timeout=30).json()
    except Exception as e: return {'ok':False,'error':'견적 실패: '+str(e)}
    total=q.get('total_cost',q.get('total')) if isinstance(q,dict) else None; pay=q.get('payment') if isinstance(q,dict) else None
    if not isinstance(total,(int,float)) or isinstance(total,bool) or total<=0: return {'ok':False,'error':'총원가 누락','quote':q}
    if price<=total*1.10: return {'ok':False,'error':'수익률 부족','total_cost':total}
    if auth.get('sku')!=skus[0] or auth.get('qty')!=qty or not isinstance(auth.get('max_total'),(int,float)) or isinstance(auth.get('max_total'),bool) or total>auth['max_total']: return {'ok':False,'error':'승인 조건 불일치','total_cost':total}
    if not isinstance(pay,dict) or not isinstance(pay.get('to'),str) or not isinstance(pay.get('wei'),int) or pay['wei']<=0: return {'ok':False,'error':'결제정보 누락','quote':q}
    try: return {'ok':True,'mode':'purchased','sku':skus[0],'qty':qty,'total_cost':total,'tx':kit.pay(pay['to'],pay['wei'],pay.get('data','0x'),role='shop'),'quote':q}
    except Exception as e: return {'ok':False,'error':'결제 실패: '+str(e)}

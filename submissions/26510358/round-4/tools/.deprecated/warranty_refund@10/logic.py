import httpx, json, os, re, fcntl

def run(args, kit):
    try:
        if not isinstance(args, dict): return {'ok':False,'error':'invalid_args','warranty_ready':False}
        mode=args.get('mode','discover')
        if mode=='discover':
            urls={'clearing':'/entities/clearing/.well-known/agent-card.json','bank':'/entities/bank/.well-known/agent-card.json'}
            entity=args.get('entity')
            if entity is not None and entity not in urls: return {'ok':False,'error':'invalid_entity','warranty_ready':False}
            cards={}
            with httpx.Client(timeout=10,follow_redirects=False) as c:
                for name,path in urls.items():
                    if entity is not None and entity!=name: continue
                    r=c.get(kit.market.rstrip('/')+path); r.raise_for_status(); card=r.json()
                    cards[name]={'name':card.get('name'),'skills':card.get('skills',[])} if args.get('skills_only') else card
            return {'ok':True,'warranty_ready':False,'cards':cards}
        if mode!='refund': return {'ok':False,'error':'unknown_mode','warranty_ready':False}
        order=args.get('order')
        if not isinstance(order,str) or not order.strip(): return {'ok':False,'error':'invalid_order','warranty_ready':False}
        with httpx.Client(timeout=10,follow_redirects=False) as c:
            r=c.get(kit.market.rstrip('/')+'/api/ledger?after=-3000'); r.raise_for_status(); raw=r.json()
            entries=raw if isinstance(raw,list) else raw.get('entries',raw.get('ledger',[]))
            own=kit.shop_url.rstrip('/')
            settles=[e for e in entries if e.get('kind')=='settle' and e.get('data',{}).get('order')==order and str(e['data'].get('shop','')).rstrip('/')==own]
            breaks=[e for e in entries if e.get('kind')=='broken' and e.get('data',{}).get('order')==order and str(e['data'].get('shop','')).rstrip('/')==own]
            if len(settles)!=1 or len(breaks)!=1: return {'ok':False,'error':'ledger_not_unique','warranty_ready':False}
            s=settles[0]['data']; b=breaks[0]['data']
            if b.get('unit')!=s.get('unit') or b.get('buyer')!=s.get('buyer') or b.get('refunded')!=0 or not (0<=float(b['hours_after_sale'])<float(b['warranty_hours']) and float(b['warranty_hours'])==float(s['warranty_hours'])): return {'ok':False,'error':'not_eligible','warranty_ready':False}
            price=s.get('amount')
            if type(price)!=int or not 0<price<=30000: return {'ok':False,'error':'invalid_amount','warranty_ready':False}
            r=c.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':'eth_getTransactionByHash','params':[s['tx_hash']]}); r.raise_for_status(); tx=r.json().get('result') or {}
            to=tx.get('to',''); buyer=tx.get('from','')
            if to.lower()!=kit.address('shop').lower() or not re.fullmatch(r'0x[0-9a-fA-F]{40}',buyer): return {'ok':False,'error':'invalid_payment_transaction','warranty_ready':False}
            received=price-price//100-210
            if int(tx.get('value','0x0'),16)!=received*10**15: return {'ok':False,'error':'payment_amount_mismatch','warranty_ready':False}
        path='tmp/test/pay_log.json' if kit.testing else 'pay_log.json'
        os.makedirs(os.path.dirname(path) or '.',exist_ok=True)
        with open(path,'a+',encoding='utf8') as f:
            fcntl.flock(f,fcntl.LOCK_EX); f.seek(0); content=f.read().strip()
            try: log=json.loads(content) if content else []
            except Exception: return {'ok':False,'error':'invalid_pay_log','warranty_ready':False}
            if not isinstance(log,list): return {'ok':False,'error':'invalid_pay_log','warranty_ready':False}
            if any(x.get('order')==order and x.get('kind') in ('refund','refund_pending') for x in log if isinstance(x,dict)): return {'ok':False,'error':'already_refunded_or_pending','warranty_ready':False}
            record={'kind':'refund_pending','order':order,'amount':price,'to':buyer}; log.append(record)
            f.seek(0); f.truncate(); json.dump(log,f,ensure_ascii=False); f.flush(); os.fsync(f.fileno())
            txhash=kit.pay(buyer,price*10**15,role='shop')
            record.update(kind='refund',tx=txhash)
            f.seek(0); f.truncate(); json.dump(log,f,ensure_ascii=False); f.flush(); os.fsync(f.fileno())
        message=f'주문 {order}의 결제 가격은 {price}원, 매장 수령액은 {received}원이며 {price}원을 전액 환불했습니다. 거래 해시: {txhash}. 추가로 드릴 금액은 없습니다.'
        return {'ok':True,'order':order,'buyer':s['buyer'],'price':price,'received':received,'refund':price,'tx':txhash,'message':message,'warranty_ready':False}
    except Exception as exc: return {'ok':False,'error':str(exc),'warranty_ready':False}

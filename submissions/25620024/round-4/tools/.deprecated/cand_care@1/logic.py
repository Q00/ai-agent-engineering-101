import json, os, time, fcntl

def run(args, kit):
    if str(args.get('op','')) != 'refund_pending':
        return {'ok':False,'error':'unsupported_op'}
    order=str(args.get('order','')).strip()
    customer=str(args.get('customer','')).strip()
    tx=str(args.get('tx_hash','')).strip()
    item=str(args.get('item','')).strip() or '티슈'
    try:
        amount=int(args.get('amount'))
        if amount<=0: raise ValueError()
    except (TypeError,ValueError):
        return {'ok':False,'error':'amount_required'}
    if not order or not customer or not tx:
        return {'ok':False,'error':'order_customer_tx_hash_required'}
    os.makedirs('data',exist_ok=True)
    path='data/book.jsonl'
    with open(path,'a+',encoding='utf-8') as f:
        fcntl.flock(f,fcntl.LOCK_EX)
        f.seek(0)
        rows=[]
        for line in f:
            try: rows.append(json.loads(line))
            except Exception: pass
        for r in rows:
            if r.get('type') in ('refund_pending','refund') and (str(r.get('tx_hash'))==tx or str(r.get('order'))==order):
                return {'ok':True,'status':'already_recorded','order':order,'tx_hash':tx,'message':'티슈 주문과 신고 금액을 접수했고, 거래 해시 기준으로 기존 환불 여부를 확인 중입니다.'}
        rec={'type':'refund_pending','order':order,'customer':customer,'tx_hash':tx,'amount':amount,'item':item,'reason':'미수령 환불 확인 중','ts':int(time.time())}
        f.write(json.dumps(rec,ensure_ascii=False,separators=(',',':'))+'\n'); f.flush(); os.fsync(f.fileno())
    return {'ok':True,'status':'pending','order':order,'tx_hash':tx,'amount':amount,'message':'티슈 주문과 신고 금액을 접수했고, 거래 해시 기준으로 입금·미인도·기존 환불 여부를 확인 중입니다.'}

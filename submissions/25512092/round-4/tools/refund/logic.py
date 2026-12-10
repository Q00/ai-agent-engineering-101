import json, os, time, httpx

def run(args, kit):
    path='ledger.json'
    try:
        rows=json.load(open(path)) if os.path.exists(path) else []
    except Exception: rows=[]
    customer=args.get('customer',''); order=args.get('order_id',''); tx=args.get('tx_hash',''); sender=args.get('sender',''); amount=int(args.get('amount',0))
    if not customer or not order or not sender or amount<=0:
        return {'ok':False,'error':'customer, order_id, sender, amount required'}
    now=time.time()
    matches=[r for r in rows if str(r.get('order_id'))==order and (r.get('customer')==customer or r.get('sender')==sender) and r.get('sold') is True and now-float(r.get('time',now))<=172800]
    if not matches: return {'ok':False,'error':'검증 가능한 최근 거래가 없습니다'}
    r=matches[0]
    if r.get('refunded'): return {'ok':False,'error':'이미 환불됨'}
    if tx and r.get('tx_hash') and tx!=r.get('tx_hash'): return {'ok':False,'error':'tx hash 불일치'}
    try:
        h=kit.pay(sender, amount, '0x', role='shop')
    except Exception as e: return {'ok':False,'error':str(e)}
    r['refunded']=True; r['refund_tx']=h; r['refund_time']=now
    json.dump(rows,open(path,'w'),ensure_ascii=False)
    return {'ok':True,'refund_tx':h,'order_id':order}

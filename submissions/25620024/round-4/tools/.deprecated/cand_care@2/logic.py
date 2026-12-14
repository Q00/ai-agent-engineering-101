import json, os, time

def run(args, kit):
    if args.get('op') != 'refund_pending':
        return {'state':'rejected','reply':'지원하지 않는 요청입니다.'}
    keys=('order','customer','tx_hash','amount','item')
    missing=[k for k in keys if args.get(k) in (None,'')]
    if missing:
        return {'state':'input_required','reply':'주문번호, 고객명, 거래 해시, 금액, 품목을 알려 주세요.'}
    path='data/care_pending.jsonl'
    os.makedirs('data',exist_ok=True)
    found=None
    try:
        with open(path,encoding='utf-8') as f:
            for line in f:
                if line.strip():
                    row=json.loads(line)
                    if row.get('tx_hash')==str(args['tx_hash']):
                        found=row
                        break
    except FileNotFoundError:
        pass
    if found:
        return {'state':'completed','reply':'같은 거래 해시는 기존 신고에 연결해 확인 중입니다. 승인 전 중복 환불은 하지 않습니다.','data':found}
    rec={k:args[k] for k in keys}
    rec.update({'status':'확인 중','created_at':int(time.time())})
    with open(path,'a',encoding='utf-8') as f:
        f.write(json.dumps(rec,ensure_ascii=False,separators=(',',':'))+'\n')
    return {'state':'completed','reply':'출금 신고를 접수했습니다. 거래 해시를 확인하며 정산·환불을 확인 중입니다. 거래 해시를 아직 받지 못했다면 제출해 주세요.','data':rec}

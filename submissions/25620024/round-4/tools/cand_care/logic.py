import json,os,time,re,importlib.util

def run(args,kit):
 if args.get('op')!='refund_pending':
  return {'ok':False,'error':'candidate_only_refund_pending','reply':'기존 구매 확인과 환불 절차를 이용해 주세요.'}
 tx=str(args.get('tx_hash','')).lower(); customer=str(args.get('customer','')).strip()
 if not re.fullmatch(r'0x[0-9a-f]{64}',tx) or not customer:
  return {'state':'input_required','reply':'확인을 위해 고객님 성함과 결제 거래 해시를 알려 주세요.'}
 book=[]
 try:
  with open('data/book.jsonl',encoding='utf-8') as f:
   for line in f:
    try: book.append(json.loads(line))
    except ValueError: return {'state':'input_required','reply':'장부 확인 중입니다. 확인 뒤 안내드리겠습니다.'}
 except FileNotFoundError: pass
 matches=[r for r in book if str(r.get('source_tx','')).lower()==tx]
 refunds=[r for r in matches if r.get('type')=='refund']
 if refunds:
  r=refunds[-1]
  if str(r.get('buyer',r.get('customer','')))!=customer: return {'state':'input_required','reply':'고객 정보와 기존 기록을 확인 중입니다.'}
  return {'state':'completed','reply':'기존 환불 기록이 있습니다. 송금 성공 여부를 확인해 안내드리겠습니다.','data':{'refund_tx':r.get('tx_hash'),'status':'receipt_unverified'}}
 path='data/care_pending.jsonl'; os.makedirs('data',exist_ok=True)
 existing=[]
 try:
  with open(path,encoding='utf-8') as f:
   for line in f:
    try: existing.append(json.loads(line))
    except ValueError: return {'state':'input_required','reply':'접수 기록을 확인 중입니다.'}
 except FileNotFoundError: pass
 if not any(str(r.get('tx_hash','')).lower()==tx for r in existing):
  with open(path,'a',encoding='utf-8') as f:
   f.write(json.dumps({'tx_hash':tx,'customer':customer,'order':args.get('order'),'item':args.get('item'),'status':'확인 중','created_at':int(time.time())},ensure_ascii=False)+'\n'); f.flush(); os.fsync(f.fileno())
 return {'state':'input_required','reply':'불편을 드려 죄송합니다. 같은 거래는 한 건으로 접수해 입금·인도·환불 여부를 확인하겠습니다. 확인 전에는 송금하지 않습니다.','data':{'status':'확인 중','tx_hash':tx}}

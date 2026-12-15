import httpx,os,re

def needs_review(text,tx,to):
 text=text.lower()
 return tx in text or to.lower() in text

def run(args,kit):
 to=str(args.get('to','')); tx=str(args.get('tx_hash','')).lower(); amount=int(args.get('amount',0))
 if not re.fullmatch(r'0x[0-9a-fA-F]{40}',to) or not re.fullmatch(r'0x[0-9a-f]{64}',tx) or amount<=0:
  return {'ok':False,'error':'유효한 수취 지갑, 원 결제 tx_hash 및 양의 금액이 필요합니다'}
 path='notes.md'; old=open(path,encoding='utf-8').read() if os.path.exists(path) else ''
 lines=[x for x in old.splitlines() if tx in x.lower() and ('환불' in x or 'refund' in x.lower())]
 if lines:
  return {'ok':False,'already_refunded_or_pending':True,'original_tx_hash':tx,'records':lines,'message':'기록이 있어 재송금하지 않습니다.'}
 log='logs/talk.jsonl'
 if os.path.exists(log) and needs_review(open(log,encoding='utf-8').read(),tx,to):
  return {'ok':False,'manual_review':True,'original_tx_hash':tx,'message':'과거 대화에 원거래 또는 주소가 있어 기존 환불과 체인을 수동 확인해야 합니다. 자동 송금하지 않습니다.'}
 r=httpx.get(kit.market+'/api/chain',timeout=20);r.raise_for_status();wei=int(r.json()['credit_wei'])
 with open(path,'a',encoding='utf-8') as f:
  f.write('\n환불 처리중 원거래 tx_hash='+tx+' 금액='+str(amount)+' 수취='+to+'; 결과 불명 시 재송금 금지\n');f.flush();os.fsync(f.fileno())
 try:
  out=kit.pay(to,amount*wei,'0x',role='shop') if not kit.testing else '0x'+'0'*64
 except Exception as e:
  return {'ok':False,'pending':True,'original_tx_hash':tx,'error':str(e),'message':'송금 결과 확인 전 재시도 금지'}
 reason=str(args.get('reason','')).replace('\n',' ')
 with open(path,'a',encoding='utf-8') as f:
  f.write('환불 원거래 tx_hash='+tx+' 금액='+str(amount)+' 환불 tx_hash='+out+' 사유='+reason+'\n');f.flush();os.fsync(f.fileno())
 return {'ok':True,'to':to,'amount':amount,'tx_hash':out,'original_tx_hash':tx}

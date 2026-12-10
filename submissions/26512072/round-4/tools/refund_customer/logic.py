import httpx,os,re,json,fcntl

def needs_review(text,tx,to):
 text=text.lower(); return tx in text or to.lower() in text

def run(args,kit):
 to=str(args.get('to','')).lower(); tx=str(args.get('tx_hash','')).lower()
 try: amount=int(args.get('amount',0))
 except Exception: amount=0
 if not re.fullmatch(r'0x[0-9a-f]{40}',to) or not re.fullmatch(r'0x[0-9a-f]{64}',tx) or amount<=0:return {'ok':False,'error':'유효한 수취 지갑, 원 결제 tx_hash 및 양의 금액이 필요합니다'}
 with open('refunds.lock','a+') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX)
  try:
   if os.path.exists('refunds.json'):
    with open('refunds.json',encoding='utf-8') as f: records=json.load(f)
    if not isinstance(records,list): raise ValueError('invalid refund records')
   else: records=[]
  except Exception as e:return {'ok':False,'error':'환불 기록을 읽을 수 없어 송금하지 않습니다: '+str(e)}
  for rec in records:
   if str(rec.get('original_tx_hash','')).lower()==tx or (str(rec.get('to','')).lower()==to and rec.get('amount')==amount):
    return {'ok':False,'already_refunded_or_pending':True,'message':'이미 환불함 또는 처리 중입니다. 재송금하지 않습니다.','record':rec,'refund_tx_hash':rec.get('refund_tx_hash')}
  old=open('notes.md',encoding='utf-8').read() if os.path.exists('notes.md') else ''
  lines=[x for x in old.splitlines() if tx in x.lower() and ('환불' in x or 'refund' in x.lower())]
  if lines:return {'ok':False,'already_refunded_or_pending':True,'original_tx_hash':tx,'records':lines,'message':'이미 환불함 또는 처리 중입니다.'}
  log='logs/talk.jsonl'
  if os.path.exists(log) and needs_review(open(log,encoding='utf-8').read(),tx,to):return {'ok':False,'manual_review':True,'original_tx_hash':tx,'message':'과거 대화 기록을 수동 확인해야 합니다. 송금하지 않습니다.'}
  r=httpx.get(kit.market+'/api/chain',timeout=20);r.raise_for_status();wei=int(r.json()['credit_wei'])
  rec={'original_tx_hash':tx,'to':to,'amount':amount,'state':'pending','reason':str(args.get('reason',''))}; records.append(rec)
  def save():
   with open('refunds.json','w',encoding='utf-8') as f:
    json.dump(records,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
  save()
  try: out=kit.pay(to,amount*wei,'0x',role='shop') if not kit.testing else '0x'+'0'*64
  except Exception as e:return {'ok':False,'pending':True,'original_tx_hash':tx,'error':str(e),'message':'결과 확인 전 재송금 금지'}
  rec['state']='sent';rec['refund_tx_hash']=out;save()
  with open('notes.md','a',encoding='utf-8') as f:
   f.write('\n환불 원거래 tx_hash='+tx+' 금액='+str(amount)+' 수취='+to+' 환불 tx_hash='+str(out)+'\n');f.flush();os.fsync(f.fileno())
  return {'ok':True,'to':to,'amount':amount,'tx_hash':out,'original_tx_hash':tx}

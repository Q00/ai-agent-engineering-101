import datetime as dt, fcntl, hashlib, json, sys, time, urllib.request
from pathlib import Path
root=Path('/home/user/student/AX')
ops=root/'ai-agent-engineering-101-round4/submissions/25512082/round-4'
sys.path.insert(0,str(ops/'runtime/v5.2'))
from market_kit import jwt_payload
state_path=root/'quick_shelf_transaction_stage_watch.json'
lock=state_path.with_suffix('.lock').open('a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
path=ops/'logs/react.jsonl'
app='http://127.0.0.1:8801'
since=dt.datetime.fromisoformat('2026-12-05T21:51:00+09:00').timestamp()
def get(url,p=None):
 r=urllib.request.Request(app+url,data=json.dumps(p,ensure_ascii=False).encode() if p else None,headers={'Content-Type':'application/json'})
 with urllib.request.urlopen(r,timeout=14) as response:return json.load(response)
def save():
 p=state_path.with_suffix('.tmp')
 p.write_text(json.dumps(state,ensure_ascii=False,indent=2)+'\n')
 p.replace(state_path)
def notice(subject,text):
 def seen():
  return any(x.get('who')==subject and x.get('text')==text for x in get('/api/state')['chat'])
 if not seen():
  try:get('/api/chat',{'user':subject,'text':text})
  except OSError:pass
 return seen()
def stages(row):
 action=row.get('action'); args=row.get('args',{})
 if action in ('checkout_offer','expiry_discount','expiry_exception'):
  mode=args.get('mode')
  try: response=json.loads(row.get('observation') or '{}')
  except (ValueError,TypeError):return []
  result=response.get('result') or {}
  if not isinstance(result,dict):return []
  if mode=='hold' and result.get('hold_ref') and args.get('agreed') is True:
   return [('구매 조건 합의 · 임시 예약',args.get('unit'),args.get('buyer'),args.get('price'),'입금·정산 전')]
  if mode=='issue' and result.get('checkout_jwt'):
   ident=hashlib.sha256(result['checkout_jwt'].encode()).hexdigest()[:12]
   return [('결제서 발급',args.get('unit'),args.get('buyer'),args.get('price'),f'전달 확인 전 · 참조 {ident}')]
  error=result.get('error') or response.get('error')
  if mode=='issue' and error and args.get('buyer'):
   return [('결제서 발급 확인 필요',args.get('unit'),args.get('buyer'),args.get('price'),'정확한 요청·예약·인증 재고 및 도구 오류 기록 대조 필요')]
 if action=='reply':
  data=args.get('data')
  jwt=data.get('checkout_jwt') if isinstance(data,dict) else None
  if jwt:
   ident=hashlib.sha256(jwt.encode()).hexdigest()
   journal=json.loads((ops/'reservation-state.json').read_text())
   matched=next(((u,r) for u,r in journal['units'].items()
                 if '0x'+ident in ({r.get('digest')} | set(r.get('digests',[])))),None)
   if row.get('observation')!='sent':
    unit,entry=matched if matched else ('',{})
    return [('결제서 전달 실패',unit,entry.get('buyer'),entry.get('price'),f'송신 실패 · 참조 {ident[:12]}')]
   if not matched:
    return [('결제서 전달 불일치','',None,None,f'송신 접수됐으나 서명 원본 해시와 일치하지 않음 · 참조 {ident[:12]}')]
   unit,entry=matched
   try:
    payload=jwt_payload(jwt,entry['payee'])
    verified=bool(payload) and payload.get('unit')==unit
   except (ValueError,KeyError,TypeError,AttributeError):
    verified=False
   if not verified:
    return [('결제서 전달 불일치',unit,entry.get('buyer'),entry.get('price'),f'원본 서명 또는 상품 단위 대조 실패 · 참조 {ident[:12]}')]
   return [('결제서 전달 확인',unit,entry.get('buyer'),entry.get('price'),f'송신 접수·서명 및 원본 해시 일치 · 참조 {ident[:12]}')]
 return []
def process(row):
 for stage,unit,buyer,price,note in stages(row):
  card=json.loads((ops/'card.json').read_text())
  label=next((x['name'] for x in card['products'] if x.get('unit')==unit),unit or '상품 식별 확인 필요')
  at=dt.datetime.fromtimestamp(row['ts']).astimezone().strftime('%m/%d %H:%M:%S KST')
  text=f'{at} · {label} · {buyer or "구매자 대조 필요"} · {price if type(price) is int else "금액 대조 필요"}크레딧. {note}.'
  if not notice(stage,text):raise OSError('미니앱 알림 수신 미검증')
state=json.loads(state_path.read_text()) if state_path.exists() else {'offset':0}
while True:
 try:
  with path.open('rb') as f:
   f.seek(state['offset'])
   while line:=f.readline():
    if not line.endswith(b'\n'):break
    row=json.loads(line)
    if row.get('ts',0)>=since:process(row)
    state['offset']=f.tell()
  state['checked_at']=dt.datetime.now().astimezone().isoformat()
  state.pop('error',None)
  save()
 except (OSError,ValueError,KeyError,TypeError) as e:
  message=type(e).__name__
  first=state.get('error')!=message
  state['error']=message
  save()
  if first:
   try:notice('거래 단계 감시 확인 필요','거래 단계 알림에서 '+message+' 오류가 발생해 마지막 확인 위치부터 재시도합니다.')
   except (OSError,ValueError):pass
 time.sleep(15)

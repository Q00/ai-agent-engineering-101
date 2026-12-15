import datetime as dt,json,subprocess,sys,time,urllib.request
from pathlib import Path
root=Path('/home/user/student/AX')
s=root/'quick_shelf_20261203_buyer_intent_watch.json'
app='http://127.0.0.1:8801'
def notify(text):
 req=urllib.request.Request(app+'/api/chat',data=json.dumps({'user':'예약 응답 감시 중단','text':text},ensure_ascii=False).encode(),headers={'Content-Type':'application/json'})
 try:
  with urllib.request.urlopen(req,timeout=12):pass
 except OSError:pass
 with urllib.request.urlopen(app+'/api/state',timeout=8) as r:
  return any(x.get('who')=='예약 응답 감시 중단' and x.get('text')==text for x in json.load(r)['chat'])
def report(text):
 p=root/'quick_shelf_20261205_reply_watch_incidents.jsonl'
 with p.open('a') as f:f.write(json.dumps({'at':dt.datetime.now().astimezone().isoformat(),'text':text},ensure_ascii=False)+'\n')
 for _ in range(3):
  try:
   if notify(text):return
  except (OSError,ValueError):pass
  time.sleep(4)
while True:
 start=time.time(); stale=False
 child=subprocess.Popen([sys.executable,'/tmp/qs-reservation-reply-watch.py'])
 while child.poll() is None:
  time.sleep(15)
  try:
   state=json.loads(s.read_text())
   timestamp=dt.datetime.fromisoformat(state['checked_at']).timestamp()
   if time.time()-max(start,timestamp)>100 and not stale:
    stale=True
    if not state.get('error',{}).get('notified'):
     report('예약 고객 응답 감시가 100초 이상 정상 조회를 완료하지 못했습니다. 마지막 확인 지점부터 재시도하고 있습니다.')
   elif time.time()-timestamp<75:
    stale=False
  except (OSError,ValueError,KeyError):
   pass
 report(f'예약 고객 응답 감시가 종료됐습니다(종료 코드 {child.returncode}). 저장된 확인 지점부터 다시 연결합니다.')
 time.sleep(5)

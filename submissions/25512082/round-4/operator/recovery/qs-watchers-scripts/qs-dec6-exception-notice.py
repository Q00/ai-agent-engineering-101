import datetime as dt
import fcntl
import json
import time
import urllib.request
from pathlib import Path

root=Path('/home/user/student/AX')
ops=root/'ai-agent-engineering-101-round4/submissions/25512082/round-4'
state=root/'quick_shelf_20261206_exception_notice.json'
lock=state.with_suffix('.lock').open('a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
app='http://127.0.0.1:8801'
talk=ops/'logs/talk.jsonl'
data=json.loads(state.read_text()) if state.exists() else {'offset':talk.stat().st_size,'since':time.time(),'delivered':[]}
def save():
    tmp=state.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False)+'\n')
    tmp.replace(state)
def get(path,payload=None):
    req=urllib.request.Request(app+path,data=json.dumps(payload,ensure_ascii=False).encode() if payload else None,headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=12) as r:return json.load(r)
def notify(key,title,text):
    if key in data['delivered']:return
    def received():return any(x.get('who')==title and x.get('text')==text for x in get('/api/state')['chat'])
    if not received():
        try:get('/api/chat',{'user':title,'text':text})
        except OSError:pass
    if not received():raise ValueError('미니앱 알림 미확인')
    data['delivered'].append(key)
    save()
def stamp(ts):
    return dt.datetime.fromtimestamp(ts).astimezone().strftime('%H:%M:%S KST')
save()
while True:
    try:
        with talk.open('rb') as f:
            f.seek(data['offset'] if talk.stat().st_size>=data['offset'] else 0)
            while line:=f.readline():
                if not line.endswith(b'\n'):break
                r=json.loads(line)
                if r.get('from') and r.get('ts',0)>=data['since'] and '잠시 바빠서 답을 못 했어요' in (r.get('reply') or ''):
                    txt=str(r.get('text',''))[:260]
                    notify(f'timeout:{r["ts"]}','quick_shelf 고객 응답 시간초과',f'{stamp(r["ts"])} 고객 문의가 시간초과됐습니다. 문의 {txt}\n결제서 발급·거래 실패 여부는 별도로 확인합니다.')
                data['offset']=f.tell()
        reserve=json.loads((ops/'reservation-state.json').read_text())
        for unit,event in reserve.get('events',{}).items():
            if event.get('kind')!='expire' or not isinstance(event.get('ts'),(int,float)) or event['ts']<data['since']:continue
            entry=reserve['units'].get(unit,{})
            listing=entry.get('listing') or {}
            label=event.get('name') or listing.get('name') or unit
            notify(f'expire:{unit}:{event["ts"]}','quick_shelf 재고 만료',f'{stamp(event["ts"])} {label} 재고가 만료 처리됐습니다. 원장·취득비 대조 결과는 정기보고에 반영합니다.')
        data['checked_at']=stamp(time.time())
        save()
    except (OSError,ValueError,KeyError,TypeError) as e:
        print(type(e).__name__,flush=True)
    time.sleep(30)

import datetime as dt
import fcntl
import json
import time
import urllib.request
from pathlib import Path

root=Path('/home/user/student/AX')
report=root/'quick_shelf_report_supplement_state.json'
state=root/'quick_shelf_report_completion_notice.json'
app='http://127.0.0.1:8801'
who='quick_shelf 2시간 정기보고 완료'
lock=state.with_suffix('.lock').open('a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
def request(path,data=None):
    payload=json.dumps(data,ensure_ascii=False).encode() if data is not None else None
    req=urllib.request.Request(app+path,data=payload,headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=30) as r:return json.load(r)
def save(data):
    p=state.with_suffix('.tmp')
    p.write_text(json.dumps(data,ensure_ascii=False)+'\n')
    p.replace(state)
def rows():
    return request('/api/state')['chat']

last=json.loads(state.read_text()).get('delivered') if state.exists() else None
while True:
    try:
        entry=json.loads(report.read_text())
        slot=entry.get('last_slot')
        if entry.get('complete') and slot and slot!=last:
            t=dt.datetime.fromisoformat(slot)
            prefix=t.strftime('%m/%d %H:%M KST')
            messages=rows()
            base=next((x for x in messages if x.get('who')=='정기보고' and x.get('text','').startswith(prefix+' 정기보고')),None)
            extra=next((x for x in messages if x.get('text','').startswith(prefix+' quick_shelf 거래 보충보고')),None)
            if base and extra:
                summary=next((l for l in base['text'].splitlines() if l.startswith('매입 ')),None)
                next_slot=t+dt.timedelta(hours=2)
                text=f'{prefix} 기본 정기보고와 거래 보충보고가 도착했습니다. 순위 {entry["rank"]}위. {summary or ""} 다음 정기보고 {next_slot:%H:%M KST}.'
                def delivered(chat):return any(x.get('who')==who and x.get('text')==text for x in chat)
                if not delivered(messages):
                    try:request('/api/chat',{'user':who,'text':text})
                    except OSError:pass
                if delivered(rows()):
                    save(dict(delivered=slot,verified_at=dt.datetime.now().astimezone().isoformat()))
                    last=slot
                    print('verified completion notice',slot,flush=True)
    except (OSError,ValueError,KeyError,TypeError) as exc:
        print(type(exc).__name__,flush=True)
    time.sleep(30)

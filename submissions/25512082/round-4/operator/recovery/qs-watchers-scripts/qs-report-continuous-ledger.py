import datetime as dt,json,subprocess,sys,time
from pathlib import Path
r=Path('/home/user/student/AX')
template=Path('/tmp/qs-sales-supplement-ledger.py').read_text()
status=r/'quick_shelf_report_supplement_state.json'
state=json.loads(status.read_text()) if status.exists() else {'last_slot':'2026-12-03T06:00:00+09:00','cursor':65514,'net':-148684.172,'rank':21}
while True:
 start=dt.datetime.fromisoformat(state['last_slot'])
 end=start+dt.timedelta(hours=2)
 s=template.replace("slot='2026-12-03T04:00:00+09:00'",f'slot={end.isoformat()!r}').replace('2026-12-03T02:00:00+09:00',start.isoformat()).replace('from_seq=64120','from_seq='+str(state['cursor'])).replace('-149375.918',repr(state['net']))
 name=f'quick_shelf_{end:%Y%m%d_%H%M}_sales_supplement.md'
 s=s.replace('quick_shelf_20261203_0400_sales_supplement.md',name)
 s=s.replace('12/03 04:00 KST quick_shelf 거래 보충보고 (02–04시)',f'{end:%m/%d %H:%M} KST quick_shelf 거래 보충보고 ({start:%H:%M}–{end:%H:%M})')
 s=s.replace('04시 거래 보충보고',f'{end:%H}시 거래 보충보고').replace('02시 20위',f'{start:%H}시 {state["rank"]}위')
 s=s.replace("if not unpriced and not expiry else",f"if not unpriced and not expiry and {state.get('complete',True)!r} else")
 if end.isoformat()=='2026-12-03T10:00:00+09:00':
  point='print(message,flush=True)'
  addition='\n'.join([
   '• 07:41 시간초과는 재고 603ms 정상 조회 뒤 모델 데스크 503(상위 429) 반복으로 발생했습니다. 답변 전 sleep·반복 조회·결제서 지연 기록 없음.',
   '• 지리멸치 B 07:18:10, 새청무쌀 B 05:53:13, 총각김치 B 03:55:02 발급. 일치 입금 및 정산 미확인. 쌀 B는 발급 원본과 송신 토큰 cert 불일치로 송신본 서명 검증 실패. 세 예약 유지.',
   '• 다음 승인 후보: 유정란 B 20구(24시간 146건, 보수적 원가 상한 6,231), 새청무쌀 B 5kg(227건, 상한 10,458), 한상궁 총각김치 B 2kg(55건, 상한 7,043). 최근 동일 등급 견적과 오래된 미납 비용은 분리. 추가 매입 없음.'
  ])
  s=s.replace(point,'message += '+repr(addition+'\n')+'\n'+point,1)
 s+='\nprint("REPORT_STATE "+json.dumps(dict(last_slot=slot,cursor=json.loads(state.read_text()).get("cursor",from_seq),net=total_realized,rank=shop["rank"],complete=not unpriced and not expiry and '+repr(state.get('complete',True))+')),flush=True)\n'
 while time.time()<end.timestamp():time.sleep(min(60,end.timestamp()-time.time()))
 for attempt in range(3):
  child=subprocess.run([sys.executable,'-c',s],capture_output=True,text=True)
  print(child.stdout,child.stderr,flush=True)
  marker=next((line for line in child.stdout.splitlines() if line.startswith('REPORT_STATE ')),None)
  if marker:
   state=json.loads(marker.split(' ',1)[1])
   status.write_text(json.dumps(state,ensure_ascii=False)+'\n')
   break
  time.sleep(60)
 else:raise RuntimeError('정기 보충보고 전달 미확인')

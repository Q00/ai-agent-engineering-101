# v90 예약 재요청 후보 — 비활성

`df87e54500b6ec4529d67171e263562eeb8f42f1` Git 바이트만 사용한다. kit `e1d1fa89…`, sales logic `819c0abe…`를 전체 SHA-256으로 검증하고, Git `test.py` 및 기록된 `permission.yml` 다이제스트를 사용해 bundle `e4e5612c…`를 재계산한다. 이 트리에 실제 `permission.yml` 바이트는 없으므로 빌더는 권한 파일이나 활성 매니페스트를 만들지 않는다.

```powershell
$stage = 'submissions/25512085/round-4/staging/reservation_retry_v90'
$candidate = Join-Path $env:TEMP ('opencode/reservation-v90-' + [guid]::NewGuid())
python -B "$stage/build_candidate.py" $candidate
python -B "$stage/test_candidate.py" -v
```

생성 파일은 `kit/agent_kit.py`, `tools/sales_handler/logic.py`, Git 원본 `tools/sales_handler/test.py`다. 출력 경로는 저장소 밖의 아직 없는 디렉터리만 허용한다. 런타임 설치·게시·재시작 명령은 없다.

- 판매 워커가 기존 미만료 예약을 재고 조회 전에 검사한다. 재요청은 파일을 그대로 둔다. 새 발급만 잠금 아래 예약을 먼저 원자적으로 저장한 뒤 서명한다. 저장 실패는 서명하지 않고, 서명 결과가 불확실하면 기존 만료까지 예약을 유지한다. 키트가 안정적인 잠금 파일을 준비하며 워커는 파일을 읽기 전용으로 열어 OS 잠금을 획득한다. 경합 중인 호출은 새 발급 없이 반환한다. 키트의 대기 요청 경로는 빌더가 낸 판매 로직 해시와 일치하는 검증 번들만 허용한다. 직접 `run`을 부르는 격리 테스트라면 프로젝트 루트에 빈 `reserved_units.json.retry.lock`을 먼저 준비한다.
- 명시적 재전송은 자동 판매 도구와 ReAct보다 먼저 처리한다. 같은 task/context, 같은 `from` 주장, 동일한 미만료 예약 및 실제 SDK 응답의 첨부 ID와 상태 메시지 ID로 확인할 수 있는 경우에만 고객이 앞서 받은 첨부의 위치를 안내한다. `talk_seen`, 감사 원장, 대화 요약은 배달 증거로 쓰지 않는다. 동일 상품/등급/수량 1 및 일치하는 `unit=`을 엄격하게 해석할 수 있는 표현만 순수 재전송으로 처리한다. 조건 혼합·변경·미확인에 대한 안전한 기본값은 새 발급 없이 만료 이후 재확인 안내다.
- SDK의 반환용 Task 복사본에서 이전 결제 첨부를 제거한다(`SendMessage`, `GetTask`, `CancelTask`; 기존 스트리밍 비활성 유지). 최초 응답의 첨부만 해당 요청의 서버 측 상태에 묶여 한 번 반환된다. `from`은 인증이 아니므로 재요청으로 JWT를 다시 제공하지 않는다. 확인 기준은 SDK가 첨부를 포함한 상태 응답을 반환한 시점까지다. 클라이언트 수신 확인 기능은 없고, 프로세스가 재시작되거나 증거가 삭제된 경우에는 원본 안내도 하지 않는다.

로컬 합성 검증은 실제 A2A SDK/ASGI 및 별도 판매 프로세스를 사용한다. 고정 시계에서 최초 `until`과 원장 파일의 전체 바이트를 비교하고, 저장 실패·서명 불확실·교차 프로세스 경합·미첨부·타 buyer/task/context·혼합/변경·만료를 확인한다. `kit/miniapp.py`의 손님 체험 경로는 당시 A2A 응답의 `data`를 읽지만 별도 고객 앱의 상점별 보관 동작까지 이 Git 트리에서 확인하지 못했다.

**운영 적용 금지:** 753건 승인 게이트와 운영 권한/ACL은 검증하지 않았다. 이 후보를 기존 키트나 판매 워커와 혼용하면 잠금 보장이 성립하지 않는다. 독립 검증에서 SDK 핸들러를 함수 모형으로 바꾸고 Executor만 호출하면 상태 응답/첨부 반환 증거를 검증할 수 없으므로 실제 SDK 요청 경로로 별도 확인해야 한다.

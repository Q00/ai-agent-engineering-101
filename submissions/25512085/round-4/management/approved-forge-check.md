# 승인 forge 컷오버 검증 후보

`build_approved_forge.py`는 확인된 `agent_kit.py` 기준 SHA에서만 후보를 만든다. `agent.goal.append.txt`에는 승인 forge 지침과 “입고창이 열리면 supply_batch를 한 번 호출한다. 개별 supply_stock 호출은 사장님이 특정 상품을 지시했을 때만 한다.”가 들어 있다. 이 파일은 운영 `agent.json`을 변경하지 않는다.

Aquarium의 임시 경로 `C:\Users\Aquarium\AppData\Local\Temp\approved-forge-check-9b746b085f9a4770b7fe1b2eb7611364`에서 `cutover.ps1 -Mode Check`를 실행했다. 신규 모듈 3개 컴파일, 실제 키트의 `cmd_run`(모의 터널·시장·지갑), `supply_batch` 레지스트리 로드 및 승인 해시 일치까지 6/6 통과. 원본 `supply_batch`의 자체 시험 9개와 공용 함수 해시 10개를 검증했고, 닫힌 사입 정책에서 지갑 없이 차단됐다. 네트워크를 차단한 모의 시험이며 실제 송금은 없다. 중복·고객 유입·기록 시험은 **가짜 브로커**에서만 수행됐다. 부팅 스모크에서 A2A SDK가 합성 카드의 빈 `skills`를 경고했으나 기동은 완료됐다.

`-Mode Apply`와 `-Mode Rollback`은 의도적으로 운영 파일을 만지기 전에 거부한다. 아직 운영용 승인 저장소 ACL·권한 검증·일회성 발행 브로커·OS 격리 재시험과 300턴 증거가 없다. 특히 승인된 시험용 `supply_batch`에는 `wallet: [pay]`, `pay_limit: 5000000`이 들어 있으므로 시험 통과가 실제 발행·송금 승인이 되지 않는다. 미래 적용본에서는 이 근거를 먼저 확보하고 같은 창에서 백업, `.pyc` 격리, 적용 후 import 및 되돌리기를 확인한 뒤 Shop 재시작을 별도 승인하에 한 번만 실행한다. 그 전에는 이 패키지를 운영에 복사하지 않는다.

## 후속 검증

Aquarium 임시 경로 `C:\Users\Aquarium\AppData\Local\Temp\approved-forge-followup-e09c84db36e14a1b90a6c549a5bb59c6`에서 8/8 통과했다. 동일 시각·동일 크기의 이전 `.pyc`가 잘못 로드되는 것을 재현하고, 임시 복제본에서 `.pyc`를 격리하면 신규 소스 및 복구 소스를 정확히 로드하는 것을 검증했다. A2A 모의에서는 v74 응답을 가짜 도구 결과로 고정하여 이전 키트와 후보 키트의 선응답·결제서 아티팩트 및 defer 시 판매매니저 대체 경로가 같은 순서와 결과를 내는 것을 확인했다. 실제 v74 도구로 300턴을 재생한 결과는 아니다.

잠금 유지 사유: 운영 측에 승인 ID를 소비하는 브로커가 아직 없다. 기존 `logon_broker.py`는 격리 실행기이며 승인 발행 브로커가 아니다. 현재 격리 실행기는 고정 판매 회귀를 사용하고, `auto_forge.read_source` 및 3단계 대상은 `sales_handler`로 제한돼 있다. 따라서 실제 브로커를 복제한 왕복 검증과 Shop `LOCAL SERVICE` 작업 SID/ACL 동등 조건의 `supply_batch` OS 격리 재시험은 완료하지 않았다. 기존 예약작업·ACL·파이프라인을 변경하거나 운영에 적용하지 않았다.

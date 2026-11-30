# 승인 forge 컷오버 검증 후보

`build_approved_forge.py`는 확인된 `agent_kit.py` 기준 SHA에서만 후보를 만든다. `agent.goal.append.txt`에는 승인 forge 지침과 “입고창이 열리면 supply_batch를 한 번 호출한다. 개별 supply_stock 호출은 사장님이 특정 상품을 지시했을 때만 한다.”가 들어 있다. 이 파일은 운영 `agent.json`을 변경하지 않는다.

Aquarium의 임시 경로 `C:\Users\Aquarium\AppData\Local\Temp\approved-forge-check-9b746b085f9a4770b7fe1b2eb7611364`에서 `cutover.ps1 -Mode Check`를 실행했다. 신규 모듈 3개 컴파일, 실제 키트의 `cmd_run`(모의 터널·시장·지갑), `supply_batch` 레지스트리 로드 및 승인 해시 일치까지 6/6 통과. 원본 `supply_batch`의 자체 시험 9개와 공용 함수 해시 10개를 검증했고, 닫힌 사입 정책에서 지갑 없이 차단됐다. 네트워크를 차단한 모의 시험이며 실제 송금은 없다. 중복·고객 유입·기록 시험은 **가짜 브로커**에서만 수행됐다. 부팅 스모크에서 A2A SDK가 합성 카드의 빈 `skills`를 경고했으나 기동은 완료됐다.

`-Mode Apply`와 `-Mode Rollback`은 의도적으로 운영 파일을 만지기 전에 거부한다. 아직 운영용 승인 저장소 ACL·권한 검증·일회성 발행 브로커·OS 격리 재시험과 300턴 증거가 없다. 특히 승인된 시험용 `supply_batch`에는 `wallet: [pay]`, `pay_limit: 5000000`이 들어 있으므로 시험 통과가 실제 발행·송금 승인이 되지 않는다. 미래 적용본에서는 이 근거를 먼저 확보하고 같은 창에서 백업, `.pyc` 격리, 적용 후 import 및 되돌리기를 확인한 뒤 Shop 재시작을 별도 승인하에 한 번만 실행한다. 그 전에는 이 패키지를 운영에 복사하지 않는다.

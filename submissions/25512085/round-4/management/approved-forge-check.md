# 승인 forge 컷오버 검증 후보

`build_approved_forge.py`는 확인된 `agent_kit.py` 기준 SHA에서만 후보를 만든다. `agent.goal.append.txt`에는 승인 forge 지침과 “입고창이 열리면 supply_batch를 한 번 호출한다. 개별 supply_stock 호출은 사장님이 특정 상품을 지시했을 때만 한다.”가 들어 있다. 이 파일은 운영 `agent.json`을 변경하지 않는다.

Aquarium의 임시 경로 `C:\Users\Aquarium\AppData\Local\Temp\approved-forge-check-9b746b085f9a4770b7fe1b2eb7611364`에서 `cutover.ps1 -Mode Check`를 실행했다. 신규 모듈 3개 컴파일, 실제 키트의 `cmd_run`(모의 터널·시장·지갑), `supply_batch` 레지스트리 로드 및 승인 해시 일치까지 6/6 통과. 원본 `supply_batch`의 자체 시험 9개와 공용 함수 해시 10개를 검증했고, 닫힌 사입 정책에서 지갑 없이 차단됐다. 네트워크를 차단한 모의 시험이며 실제 송금은 없다. 중복·고객 유입·기록 시험은 **가짜 브로커**에서만 수행됐다. 부팅 스모크에서 A2A SDK가 합성 카드의 빈 `skills`를 경고했으나 기동은 완료됐다.

`-Mode Apply`와 `-Mode Rollback`은 의도적으로 운영 파일을 만지기 전에 거부한다. 아직 운영용 승인 저장소 ACL·권한 검증·일회성 발행 브로커·OS 격리 재시험과 300턴 증거가 없다. 특히 승인된 시험용 `supply_batch`에는 `wallet: [pay]`, `pay_limit: 5000000`이 들어 있으므로 시험 통과가 실제 발행·송금 승인이 되지 않는다. 미래 적용본에서는 이 근거를 먼저 확보하고 같은 창에서 백업, `.pyc` 격리, 적용 후 import 및 되돌리기를 확인한 뒤 Shop 재시작을 별도 승인하에 한 번만 실행한다. 그 전에는 이 패키지를 운영에 복사하지 않는다.

## 후속 검증

Aquarium 임시 경로 `C:\Users\Aquarium\AppData\Local\Temp\approved-forge-followup-e09c84db36e14a1b90a6c549a5bb59c6`에서 8/8 통과했다. 동일 시각·동일 크기의 이전 `.pyc`가 잘못 로드되는 것을 재현하고, 임시 복제본에서 `.pyc`를 격리하면 신규 소스 및 복구 소스를 정확히 로드하는 것을 검증했다. A2A 모의에서는 v74 응답을 가짜 도구 결과로 고정하여 이전 키트와 후보 키트의 선응답·결제서 아티팩트 및 defer 시 판매매니저 대체 경로가 같은 순서와 결과를 내는 것을 확인했다. 실제 v74 도구로 300턴을 재생한 결과는 아니다.

잠금 유지 사유: 운영 측에 승인 ID를 소비하는 브로커가 아직 없다. 기존 `logon_broker.py`는 격리 실행기이며 승인 발행 브로커가 아니다. 현재 격리 실행기는 고정 판매 회귀를 사용하고, `auto_forge.read_source` 및 3단계 대상은 `sales_handler`로 제한돼 있다. 따라서 실제 브로커를 복제한 왕복 검증과 Shop `LOCAL SERVICE` 작업 SID/ACL 동등 조건의 `supply_batch` OS 격리 재시험은 완료하지 않았다. 기존 예약작업·ACL·파이프라인을 변경하거나 운영에 적용하지 않았다.

## 복제 승인 브로커와 커널 재시험

최종 임시 준비본: `C:\Users\Aquarium\AppData\Local\Temp\approved-forge-fullcheck-a766f4a9cb444b7489be5a45fcc07269`.

- `cutover.ps1 -Mode Check`: **9/9**. 복제 대기열에 들어간 정확한 3개 파일을 운영 측의 `approve()` 경로로 발행했다. 후보 키트의 실제 `Mind.run_once`가 모델의 승인 참조를 `forge_tool`로 호출해 별도 `shop-inbox`에 적재했다. 복제 운영 작업자의 `work_once()`가 시험 중 고객 유입 시 보류하고, 유휴 복구 후 격리용 별도 프로세스의 결과·지문을 확인해 1회 포인터를 게시했다. 복제 `react.jsonl`, `forge.jsonl`, 로드된 번들 지문, 중복 거절을 확인했다. 운영 브로커 기본 설정은 이 포인터나 승인서를 읽지 않는다.
- `check-approved-forge-kernel.ps1 -Stage <준비본>`: 전용 복제 예약작업을 Shop과 동일한 `LOCAL SERVICE` 및 `ProcessTokenSidType=Unrestricted`로 실행하되 작업 SID는 별도로 발급했다. AppContainer capability 0, 프로세스 1개 제한, 로컬 양성 연결 대비 AppContainer 루프백 차단, 독립 ACL 파일의 읽기 거부를 확인했다. 동일 패키지 `supply_batch` **9/9**, 수금 지갑 호출 **0**, 번들 `3e58d617…` 일치. 예약작업은 제거했으며 증거는 `C:\ProgramData\AquariumForgeClone-7570a6383bcf4451ba594c1f646d9161\job\receipt`에 남겼다. 실 Shop 작업 SID로 실행한 것은 아니다.
- 적용안 ACL: `tool-forge/approved-forge` 아래에서 `inbox`, `requests`, `results`, 로그, 발행 폴더는 관리자/SYSTEM 또는 전용 운영 작업자만 쓴다. `approvals`는 운영자 쓰기, Shop SID 읽기. `shop-inbox`에는 승인 참조만 드롭하도록 Shop SID에 해당 폴더의 생성 권한만 부여한다. 격리 자식은 승인서 원본·포인터·저널·운영 지갑에 접근하지 못하며, 입력 복제본 읽기와 작업 폴더 쓰기만 가능해야 한다.

**잠금 유지:** 위 시험은 두 스택을 각각 검증했다. 운영용 권한으로 `work_once()`를 상설 작업자에 연결해 한 흐름에서 실제 커널 영수증을 발행 게이트까지 검증한 것은 아니다. Shop에서 승인 제시부터 게시 직전까지 A2A 신규 접수와 경쟁하지 않을 유휴 인계와 운영 ACL 교차 테스트도 미완료다. 검토 근거는 시험 스키마 합성값이고 실 300턴 승인 증거는 아니다. `Apply/Rollback`은 이 조건을 통과한 단일 컷오버본에서만 열어야 한다.

## 통합 시험과 비활성 파일 컷오버

- 통합본 `approved-forge-integrated-29ba60dca83e42839abe0523bcda2654`: `Check` **9/9**. 복제 브로커가 판매매니저의 승인 참조를 받은 뒤 동일 승인 바이트로 기존 AppContainer 테스트를 실행했다. 승인 SHA·기존 테스트 통과 결과·유휴 여부를 검증하여 유입 시 보류한 뒤 1회 발행, 번들 SHA와 기록·로드를 대조했다. 다른 지문의 시험 결과는 **1건 거부**했다. `supply_batch` 9/9 및 송금 0건.
- 승인된 동등 조건의 차이: `LOCAL SERVICE`, Unrestricted, AppContainer capability 0, 입력 읽기 전용·작업 폴더만 쓰기는 같다. **작업 SID, 임시 ACL의 객체 경로, AppContainer 프로필**은 별도다. 고객 유입과 입고창 타이밍은 합성이다. 기존 운영 작업과 권한을 수정하지 않았다.
- `approved-cutover-stage-c29b189dcfcd45278a604eaaaada0bbb`의 `Apply/Rollback`은 복제 파일에서 백업·SHA/ACL 확인·`.pyc` 격리·이전 파일 복원을 통과했다. `Apply -StageDisabledOnly -ExpectedAgentSha <검토 SHA>`로 비활성 키트·지침만 교체할 수 있다. 되돌리기는 `Rollback`. 두 명령 모두 운영에서는 Shop 중지 후에만 동작하며 시작 명령은 실행하지 않는다. 라이브 브로커 배선과 실제 운영 승인 패키지 소비는 열지 않았다.
- 적용 전 `Check`, 별도 승인, 90초 무문의·예약 0·공식 입고창 닫힘, 해시가 유지된 날에만 Shop Stop/Start 1회를 묶는다. 적용 직후 보고 첫 줄에 새 8800 `/quicktunnel` 주소, 외부 무인증 401, 19+ 도구(`sales_handler` 포함)·`not loaded` 0·장터 재참가, 첫 자연 발생 문의의 선응답을 확인한다. 비활성 설치에서 `forge.jsonl` 새 행은 없어야 한다. 라이브 브로커·실승인 경로가 별도로 열리면 첫 실제 승인 호출의 시험·발행 시각과 `forge.jsonl`·레지스트리 일치 여부를 기록한다.

## 활성화 준비: 스위치 및 포인터 복원

- `approved-forge-switch.default.json` 기본값은 false다. `ApprovedForge`, Shop 참조 드롭, 운영 측 승인·큐 소비·포인터 게시가 파일을 다시 읽는다. 없거나 잘못된 파일은 꺼진 것으로 취급한다. `approved_forge_control.py`는 같은 게시 잠금을 사용해 원자 교체한다. 거부 시 운영자가 잠금을 임의 삭제하지 않고 결과·저널을 대조한다. 이 스위치는 기존 일반 제안 접수나 기존 3단계 자동 발행을 제어하지 않는다.
- 합성 복제본 명령만 제공한다: `python approved_forge_control.py --clone <복제본> enable`, `... disable`, `... rollback-pointer <request_id> <expected_bundle>`. 복원은 명시적으로 꺼진 상태에서 성공 기록과 현재 포인터가 일치하고 그 이전 상태가 부재였을 때만 허용한다. 버전 바이트와 원본 로그를 보존한다.
- Aquarium 임시 검증 `approved-forge-switch-check-8607b286155140a390f6ef71963aa6f7` **10/10**. AppContainer `supply_batch` **9/9**, 실제 송금 **0**. 스위치 끈 상태의 승인·소비 거절, 유휴가 복구돼도 끈 동안 포인터 미게시, 다시 켠 복제본에서 1회 발행, 꺼야 복원 가능한지 확인했다. 운영 파일에는 적용하지 않았다.
- 운영 ② **미준비**: 새 운영 SHA에서 시작하는 설치본, 상설 브로커와 Shop의 최종 유휴 인계·교차 ACL 검증, 실제 `sales_handler` v77 동등 300턴 재생이 남았다. 이 버전의 A2A 모의 검증은 기존 v74 합성 응답을 사용했다. 이전 Apply/Rollback은 최초 비활성 설치용이며 현재 설치본에 재사용하지 않는다. 활성화용 운영 명령은 발급하지 않는다.

## 현 설치본 기준 Check

- Aquarium 임시 준비본 `phase2-2c302aba2e5d4a2d873379c74f1b950d`의 `cutover.ps1 -Mode Check`: **11/11**. ① 설치본 SHA `96c43d6b…`을 기준으로 후보를 만들었다. 운영 레지스트리의 `sales_handler` v78(소스 `7935f5f9…`)을 읽기 전용으로 고정하고, 합성 문의 300턴에 대해 실제 핸들러의 선응답·아티팩트·발급 페이로드가 기준/후보에서 일치했다. 모의 서명 200회, 실제 송금 0건. AppContainer `supply_batch` 9/9. 실 고객 문의나 실제 토큰으로 시험하지 않았다.
- 컷오버 직전에 `Check`를 다시 실행한다. 키트 SHA를 전후 확인하고, 300턴 비교 전후 활성 판매 핸들러의 스냅샷과 레지스트리 지문을 다시 확인한다. 시험 도중 바뀌면 실패로 처리한다.
- 이 결과는 Shop 측 유휴 판정과 복제 브로커 왕복을 검증했지만, 상설 작업자 설치, 공식 입고창 상태 공급, 신규 A2A 접수와 포인터 게시 사이 동시성 제어, 운영 동등 ACL 교차 실행은 검증하지 않았다. ② `Apply/Rollback`은 차단하고 운영 스위치 명령은 제공하지 않는다.

## 공식 입고창 읽기

- `approved_forge_market.py`는 공식 `/api/restock`에서 Shop이 읽는 `restock-status.json` 형식으로 필요한 필드만 원자적으로 갱신한다. 열린 창, 오래된 응답, 형식 오류, 시간초과를 유휴로 인정하지 않는다. 단일 단위 시험 통과; Aquarium에서 공식 응답의 `open`, `now`, `opens_at` 타입과 시각 신선도를 읽기 전용으로 확인했다.
- 공식 응답만으로는 Shop과 브로커 사이의 마지막 경합을 막지 못한다. 상설 작업자의 게시 임계구역을 Shop A2A 접수와 공유하도록 연결하고, 별도 복제 작업 SID에서 ACL과 경합을 한 흐름으로 검증하기 전에는 ② 쓰기 잠금을 풀지 않는다.

## 승인 발행 범위 축소

- 승인 발행은 계속 `supply_batch` v1만 허용한다. 브로커는 Shop과 같은 권한 파서로 승인 저장 시와 소비 시의 정확한 `permission.yml`을 읽고 `handles: [a2a]`를 거부한다. 기존 판매 도구공방 배포 경로는 변경하지 않았다. 비A2A 발행에는 새 공용 잠금을 추가하지 않았다.
- Aquarium 임시 준비본 `phase2-e36c3ec4d6e7481ab86cf866e1b5b395`에서 `Check` **12/12**: SHA가 올바르지만 A2A 권한이 있는 후보 1건 거부. 신규 A2A 실행 중 `supply_batch` 포인터를 게시한 합성 1건에서 `sales_handler` v78 선응답과 발급 결과가 기준과 일치했다. v78 300턴 재생도 일치했다.
- `check-approved-forge-acl.ps1` 별도 시험 통과: 두 복제 `LOCAL SERVICE` 작업 SID로 Shop의 승인·스위치·포인터 읽기, 드롭 생성 및 보호 파일 쓰기 거부, 작업자의 드롭 읽기·스위치 쓰기 거부·게시 쓰기를 확인했다. 이 시험은 상설 작업자 설치나 운영 ACL 변경이 아니다.
- ② `Apply/Rollback`과 운영 스위치는 여전히 미제공이다. 복제 ACL을 실제 브로커 작업자 설치·제거 스크립트와 기존 샌드박스 연결에 반영한 뒤 설치 왕복을 검증해야 한다.

## 예약 작업자와 기존 샌드박스 연결 시험

- `check-approved-forge-kernel.ps1 -Stage <임시 준비본> -WorkerRoundTrip`: Aquarium의 새 `LOCAL SERVICE` 예약 작업 `AquariumForgeClone-f44299b5bf8740c2a6a2ac25fb3b1e00`을 등록하고 기본 꺼짐을 확인했다. 복제 스위치를 켠 뒤 그 프로세스가 합성 운영 승인을 소비하여 기존 `isolated_run.run`으로 정확한 `supply_batch`를 시험했다. 9/9, 실제 송금 0건, SHA `3e58d617…`, 1회 발행 및 재소비 차단. 복제 스위치를 다시 끈 후 포인터 복원 및 예약 작업 제거를 확인했다.
- 증거가 입증하는 것은 복제 예약 작업과 AppContainer 왕복이다. 정시/재부팅 감독, 운영 유휴 공급과 공식 승인 소비, 스위치 원자 교체 시 운영 읽기 ACL 보존은 검증하지 않았다. 복제 경로의 합성 유휴·승인 값을 운영으로 승격하지 않는다. ② 운영 `Apply/Rollback`은 잠금 상태다.

## ② 운영 스크립트

- 준비본의 `cutover.ps1 -Mode Apply`는 ① 해시가 유지되고 Shop이 정지했을 때만 동작한다. 이전 키트·ACL을 별도 백업하고, `Aquarium Approved Forge Worker`를 비활성 등록하며 Shop과 작업자를 시작하지 않는다. 되돌릴 때는 먼저 스위치를 끄고 발행된 포인터가 있으면 복원한다. 작업자가 종료되고 Shop을 별도 승인으로 정지한 뒤 같은 준비본의 `-Mode Rollback`을 실행한다. 원래 도구 버전 파일과 로그는 삭제하지 않는다.
- 관리자 검토 패키지는 `C:\ProgramData\AquariumMarketApproval\tool-forge\approved-forge\inbox\<request_id>`에 정확한 세 파일, `approval.json`, `review.json`을 넣는다. 배치 중간 상태를 피하려면 같은 볼륨에서 임시 디렉터리를 검증한 뒤 최종 이름으로 변경한다. 합성 승인 자료는 운영에 넣지 않는다. `dryrun.ps1`은 운영 승인이 읽히는지 확인하지만 이를 승인 저장소로 발행하지 않는다.
- 운영 명령: 설치 경로의 `dryrun.ps1`, `switch-on.ps1`, `switch-off.ps1`, `restore-pointer.ps1 -RequestId <id> -BundleSha <sha>`. 활성화 전에 `allow_restock=false`를 별도 확인한다. 포인터 복원 직후 레지스트리가 이전 스냅샷을 유지할 수 있으므로, 로드가 정리됐다고 가정하지 말고 확인한다. 파일 롤백 외 별도 Shop 재시작이 필요하면 다시 승인받는다.
- 검증 범위는 `cutover.ps1 -Mode Check`의 스크립트 구문·경로·해시 검사와 기존 복제본 검증이다. 운영 `Apply`, `Rollback`, `dryrun`, 켜기/끄기, 운영 포인터 복원과 Shop 재시작은 실행하지 않았다.

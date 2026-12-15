# 기존 크리넥스 서비스 접선 — 부분 완료, 운영 미배포

## 실제 검증
- 단일 Claude native executable 호출, init.model=claude-opus-5-5 확인. 설정 30턴/$3, 추가 호출/fallback 없음. 소스 첫 Write는 관측 assistant message 7번째, 테스트 Write 8번째.
- `sale_service.py`, `test_sale_service.py` 신규 작성. 부모 독립 재실행 5개 테스트 PASS: 실제 loopback public agent_app HTTP POST → 초기화 Toolbox → 원 forge_runner subprocess → 실제 HTTP Signer → ephemeral SDK JWT. 단위/SKU/C/fixture가격9692/URL/task 및 인증서 암호 검증.
- 기본 HOLD, 동시 3주문 중 1건만 발급, 다른 유닛/등급/URL/도구/pay/sign/pay_x402/foreign grant/만료 거절. 재고이탈 거절. 별도 OS rollback CLI가 로드된 runtime ACK 확인 및 의무 1행 보존.
- native price_reader 소비는 기존 native_sale 경로에서 실행했으나 **과거가격+과거시계 FIXTURE**이다. 새 공식가격 provider 완료 증거가 아니다.
- production 보호 대상 해시 drift 없음. 실제 actor/터널 재시작/거래/서명/quote/forge 호출 없음. UNKNOWN/매입 pause 유지.

## 미완료 — 접선 전체 완료/운영가능이라 부르면 안 됨
1. start CLI는 activation 파일 설치일 뿐 서비스 listener/bootstrap을 시작하지 않는다. 테스트는 HOLD private wrapper를 throwaway subclass에 적용하므로 실제 hm.install/실제 launch admission 전체 증명 아님.
2. 실행가능 fresh 공식가격 activation provider가 없다. price_source.kind 문자열 검사만으로 원본/source/TTL/parent 권한 증명 안 된다. opened_by=parent도 단순 자기주장 문자열이다.
3. buyer-fixture는 서버 journal의 claimed_from일 뿐 인증된 buyer 또는 JWT buyer 바인딩이 아니다. 원 JWT는 task 바인딩이며 buyer 필드 추가는 기존 permit에서 거절된다.
4. 서명 후 인도 직전 fresh inventory/grade/storage 검사 미구현. post-sale departure 테스트는 다음 주문 거절만 증명한다. TTL은 발급시 permit 제한이며 이미 발급한 JWT의 clearing 만료 강제 증명 아님.
5. 동시주문은 한 runtime 스레드 경합 검증이다. OS 복수 서비스 간 중복 방지/의무기록 crash durability 별도 미검증.
6. 비용은 COST BLOCKED 유지. 실제확정 원가8757.175, 유닛별 storage 불명. SDK inventory만으로 whole-shop due가 해당 시점 인도까지 상한임을 보장 못하여 production 차단. fixture가격9692/SDK shopfee306에서 과거5238까지 빼면 -4609.175: 이 fixture가격은 보수상한 조건 통과가격 아님. 미래 보관료0/배분확정/추가지급 없음.
7. 18550 readonly proposal 및 54875/54863을 살아있는 C주문이라 해석하지 않았고 원 publication=false 변경 없음.

## 정확한 재현 argv (Root cwd, 모두 오프라인)
```
.venv/Scripts/python.exe evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565/SALE_NATIVE_OPUS_20261201/test_sale_service.py
.venv/Scripts/python.exe evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565/SALE_NATIVE_OPUS_20261201/sale_service.py start --state-dir <PARENT_STATE_DIR> --activation <PARENT_ACTIVATION.json> --mode production
.venv/Scripts/python.exe evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565/SALE_NATIVE_OPUS_20261201/sale_service.py rollback --state-dir <SAME_STATE_DIR> --activation-id <EXACT_ACTIVATION_ID> --wait 15
```
위 두 parent 경로/id는 명시 placeholder이며 승인 artifact가 만들어진 적 없다. production start는 비용 차단 때문에 HOLD exit4가 정상이다. rollback은 로드 runtime 없으면 ACK없음 exit5이며 성공이라 부르지 않는다. 무승인 운영 실행 금지.

## 실행 문제/원본
Claude author foreground terminal은 요청600초에도 backend420초 timeout으로 종료. PID/launcher 모두 부재 확인, 최종 result/비용/프로세스 exit receipt 없음. 마지막 author report 작성 Bash는 quote EOF exit2. 추가 모델 호출 없이 저장 소스를 부모가 검증하고 이 보고서를 작성했다. 비용은 $3 설정만 확인했고 최종 실사용 금액은 미관측이다.

원본: SERVICE_LAUNCH.json (실제 native argv/model/maxturn/budget), SERVICE_INIT_VERIFIED.json, SERVICE_AUTHOR_STREAM.jsonl/.stderr, service_receipts/, SERVICE_PARENT_TEST.stdout/.stderr, SERVICE_PARENT_VERIFICATION.json. SERVICE_IMPLEMENT_RESULT.json 및 SERVICE_SOURCE_MANIFEST.json은 부모 검증 산출물이다. author 문서로 소급 귀속하지 않는다.

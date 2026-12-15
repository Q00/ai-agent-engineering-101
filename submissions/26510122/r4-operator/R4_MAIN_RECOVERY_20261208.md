# R4 본체 종료와 복구 (2026-12-08)

최초 종료18:02:41 KST. WSL은 계속 가동 중이었다. 공식 SDK의 정기 재등록에서 worker_bootstrap.market_class가 /api/agents 기존 가게 검증을 하다가 TLS ConnectTimeout을 냈고, SDK가 처리하는 SystemExit가 아닌 HTTPError가 밖으로 나가 본체를 종료시켰다. 메모리 OOM 증거가 아니라 명시적 예외 종료다.

자동 재시작은 forum_marketing18이 설치된 상태에서 본체의 cold validator가 forum15만 허용해 실패했다. 본체뿐 아니라 정산 worker·공개 재고 관측도 의존성이 끊겼고 터널은 종료됐다. 최근 engine 조립 검증과 별개로 원본 본체 재시작 검증을 누락한 문제다.

## 수정과 실제 복구

- protected main_cold_stock_admission_v2에 실제 forum18의4개 파일 해시를 고정. managed_launcher의 verifier는 그 정확한 버전·해시·기존 서명/송금 없는 포럼 권한을 확인한다. 검증을 제거하거나 임의 도구를 허용하지 않았다.
- worker_bootstrap은 기존 가게 검증/공식 join의 HTTPError를 SDK가 정기 갱신에서 처리하는 SystemExit로 변환한다. 검증 실패 시 join·토큰 갱신을 실행하지 않고 기존 리스너를 유지한다. 가게·지갑 불일치는 계속 거부한다. 초기 기동 실패는 systemd 재시도 대상으로 남는다.
- 이 관리 코드의 새 SHA를 front SHARED에 정확히 반영했다. dispatcher/refund/native 가격 정책 바이트는 동일하다. 최종 release `1b08c0f7636530a97308c49233d97c0f72da5765a90adb43c3d3bd553df45384`. 기존18811 router·18812 engine만 같은 포트로 갱신.
- 기존 가게 outseop-r4와 기존 두 지갑으로18:38:40 재등록. 외부 접속 https://perception-leading-priorities-nearest.trycloudflare.com. 이전 stable-leu-below-the 주소는 만료됐으므로 재사용하지 않는다. 새 가게·지갑·DB를 만들지 않았다.
- 본체/정산 worker/문의 engine/router 모두active, 내부·외부 Agent Card200. 정산 worker의 current=true 확인. 새로운 정산을 확인한 것과 구분한다.

## 이전 대화

원본 본체의 메모리 Task17건과 이전 URL을 고정한 구 front의28건이 조회 불가였다. 기존 SQLite legacy_snapshots의45건은 모두 배포 직전 원문 SHA와 일치했다. 같은 익명 scope/확인된 원 소유자의 GetTask에만 원 소유자 실패 시 보관된 읽기 사본을 반환한다. 응답 헤더 x-r4-task-snapshot=archived로 표시한다. Authorization/Cookie가 있는 요청에는 이 fallback을 쓰지 않는다. SEND/CANCEL/새 결제는 원 소유자로만 보내며 캐시를 실행하거나 재전송하지 않는다.

실제 GetTask233/233 원문 SHA 동일을 재확인했다. 지갑·agent.json·10% 처분 프로필·서명13건 JWT/금액/단위 모두 유지. 미정산8/기존 정산4도 그대로다. 기존 DB는 SQLite backup으로 보호했고 실제 운영 시험 결제·수동 금융 호출0이다.

## 검증과 한계

실제 본체 플래그로 managed_launcher check 통과(7개 SDK 파일, join/모델/지갑 생성0), 네트워크 오류·잘못된 지갑·정상 토큰 내보내기 회귀3개 통과, TaskStore/router51개 통과, HOST127통과/1별도제외, 격리ASGI3통과/기존기대실패1. 실제 engine assemble smoke도 통과했다. 최초 legacy read 시험188/233과 fallback API 오타 테스트 실패도 보존했다. 최종233/233만 복구 완료로 표시한다.

직접 운영 고객 문의를 재전송하거나 운영 테스트 결제권을 발급하지 않았다. 회복 직후 신규 정산은 확인하지 못했다. 합성/가동 확인과 실제 판매 성과를 구분한다. 새 timer/포트/모델 연쇄0, R3와 중단된 예약 작업은 계속 중단이다. 처분가와 상품 광고 정책은 유지, 소개 모집 광고는 계속 보류.

이후 canonical native 도구 교체 전에는 engine뿐 아니라 실제 systemd 환경의 본체 cold check도 필수다. 터널 회전 후에는 본체 등록 지갑·시장 URL·문의 engine 문맥·worker current 및 기존 GetTask를 함께 확인한다.

검증 시각 2026-12-08T18:50:34+09:00. [증거](evidence/20261208-main-recovery/).

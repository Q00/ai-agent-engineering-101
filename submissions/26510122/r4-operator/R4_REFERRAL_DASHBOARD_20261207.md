# 소개 서비스 장부와 실제 대화 보기

적용: 2026-12-07 06:03:06 KST. engine release `82e6a6684c9968f97df16d51d0abbd4c83b527ca870b9552fe0cb9f9810d2571`. dashboard는 deploy/dashboard_referrals_v1 패키지로 기존 8765 서비스만 전환했고 Tailscale Serve 8766 주소와 R3 경로는 유지했다.

## 화면

/r4의 ‘소개 서비스’에서 다음을 구분한다.

- 등록 협력샵 전체 수와 현재 유효 계약 수, 살아 있는 견적 수.
- 누적 소개 확인서 수와 최근 소개 상태.
- 청구 건수·금액, 아직 입금되지 않은 건수·금액.
- native 도구가 체인 영수증을 검증한 실제 소개비 입금 건수·금액.

서비스료를 상품 매출·정산 건수·순이익에 더하지 않는다. 소개 서비스 지표는 누적 장부 기준이며, 일반 거래의 1/6/24/72시간 비교와 혼합하지 않는다. 대화 목록은 선택 기간 기준이고 ‘실제 대화’가 기본이다. 정확한 운영자 기록으로 지정한 점검 Task만 점검으로 제외한다. 고객이 점검이라고 말하거나 이름을 사칭한 것만으로 제외하지 않는다. 임시 fixture 디렉터리는 읽지 않는다.

## 실제 대화

- 일반 문의: 기존 production decision trace의 실제 customer와 customer_received 원문을 문의 상세의 ‘실제 요청과 응답’에서 읽는다.
- 소개 서비스: 새 호스트의 요청·응답 append-only 감사 기록을 읽는다. 서명 동의·청구·입금 처리 로직이나 native 권한은 변경하지 않았다.
- 과거 소개 Task: 기존 SDK protobuf Task에 남은 history·최종 status message·data artifact를 읽는다. 없는 중간 응답이나 메시지별 시각은 복원하지 않는다. 새 감사 기록이 있으면 같은 Task의 과거 fallback과 중복 표시하지 않는다.
- wallet/JWT/서명/API키/권리코드/nonce/이메일/전화번호는 공통 정책으로 마스킹한다. 새 감사 로그는 저장 전에도 마스킹한다. 기존 원본 로그와 Task DB를 수정하지 않는다. 실제 고객 대화 원문과 스크린샷은 Git에 넣지 않았다.

대화 API는 `/api/r4/conversation?kind=customer|referral&id=화면의_불투명ID`이며, 기존과 동일하게 loopback·정확한 tailnet Host·동일 Origin 검사 뒤에만 읽힌다. 파일 경로, 지갑, 서명, 권리코드를 직접 지정하는 API가 아니다. 모든 DOM 메시지는 textContent로 넣는다.

장부에 과거 등록·입금 확인 시각이 없으면 ‘미기록’이다. 새 감사 기록의 성공 응답이 있는 경우에만 그 응답 시각을 보여준다. 이는 블록 시각이 아니라 입금 확인 응답 시각이다. 장부 장애는 미확인으로 표시하며 0으로 만들지 않는다.

## 현재 상태·보존

화면 검증 시 실제 협력샵0/소개0/청구0/소개비 입금0. 실제 소개 대화0, 운영 점검3. 일반 고객 대화는 기존 실기록에서 읽혔다. 광고는 보류이며 메시지·포럼 게시·모집을 실행하지 않았다.

기존 GetTask 195건, 기존 서명 13건·미정산 8건과 DB·장부·지갑·재고·매입·정책 보존 대조가 모두 일치했다. 모든 native 도구와 권한·상품 판매 로직은 그대로다. engine은 같은 포트에서 로깅만 교체했고 본체·worker는 유지했다. 대시보드 읽기는 SQL mode=ro/PRAGMA query_only로 제한했다. 새로운 광고 작업·timer·proxy·매입·송금은 없다.

## 검증

- dashboard 단위24통과: 청구와 입금 분리, 누적 집계, 소스 없음=미확인, DB 무변경, 마스킹, 정확한 점검 제외.
- host 단위126통과·별도 ASGI 1skip. 실제 SDK A2A describe/discover/서명 상태 조회 통과, 모델 호출0. 격리 ASGI stub3통과·기존 예상 실패1 유지. 새 모델 판단이나 금융 native를 변경하지 않아 외부 모델 비교를 반복하지 않았다.
- Node syntax 통과. Headless Edge 실제 화면에서 지표4개·광고 보류·기본 실제대화 필터·점검3건·소개 대화2메시지·일반 대화2메시지·마스킹·모바일390px 가로 넘침 없음·JS 예외0을 확인했다.
- HTTP 실제 일반/소개 대화 API200, 잘못된 ID 경로400, 다른 Origin403. 원격 Tailscale 페이지와 API200. 화면이 보인다는 사실과 신규 거래 성공은 별개다.
- 첫 source-path/Node 파일 접근/CDP/브라우저 시도의 실패와 재검증은 FAILURE-NOTES.md에 남겼다.

## 유지보수

원본 대시보드는 dashboard/, 배포는 deploy/dashboard_referrals_v1/의 manifest로 고정했다. dashboard/dialogue_privacy.py는 src/r4_operator_host/dialogue_privacy.py와 같은 바이트를 배포한 복사본이며, 두 해시를 함께 대조한다. 이후 변경은 새 배포 폴더로 만든다. 광고 보류를 해제하거나 기존 예약 작업을 켜지 않는다.

`dashboard/test_dashboard.py`와 `test_referrals.py`는 임시 DB로 실행한다. `qa/dashboard_browser.mjs PROFILE OUTPUT [BASE_URL]`은 운영 수락용 검사이고, headless Chrome/Edge의 DevToolsActivePort가 있는 별도 프로필과 완료된 일반 문의 및 알려진 점검 대화가 필요하다. 데이터가 없으면 운영 DB에 더미를 넣지 않는다.

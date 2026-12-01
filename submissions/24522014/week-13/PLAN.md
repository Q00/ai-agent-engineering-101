# Week 13 계획

기준 문서는 저장소 루트의 week-13.html(main aa05df63)이다. 1단계 시점에 weeks/week-13/README.md와 scripts/check_week13.py는 없다. 아래 파일과 명령은 PLAN.md, RECORDER.md 말고는 아직 없으며 이후 단계에서 만든다. 인용은 HTML 태그를 뺀 글자이고, 줄 번호는 그 파일의 줄이다.

## 단계

1 PLAN.md + RECORDER.md → 2 contract.py → 3 mock_payment.py + mandate.json → 4 state.py → 5 run_trade.py + logs/ → 6 refund.py → 7 verify.py + tests/ → 8 README.md, REPORT.md, 비밀 검사, 사용자 승인 뒤 PR

## 1. 제출물과 채점 기준

| 번호 | 강의 원문 (week-13.html 줄) | 파일 | 확인 방법 |
|---|---|---|---|
| D1 | "팀 미니앱에서 협상→계약→결제→정산→기록을 한 번 완결한 거래의 전체 로그를 제출한다" (791) | run_trade.py, logs/trade.jsonl | `python run_trade.py` 종료 코드 0, 그 로그로 `python verify.py logs/trade.jsonl --mandate mandate.json` 통과 |
| D1-순서 | "이벤트가 순서대로 담겨야 한다" (791) | logs/trade.jsonl | verify.py: (1) 합의문 → (2) 계약 → (3) 라우팅 → (4) 장부 항목·잔고 합 → (5) settled 이벤트 순서 검사 |
| D1-합 | "(4) 정산 후 세 계정의 장부 항목과 잔고 합(0이어야 함)" (791) | state.py, mock_payment.py, logs/trade.jsonl | verify.py: 항목을 다시 더해 세 잔고와 합 0 확인 (기록된 잔고를 믿지 않음) |
| D1-재생 | "제3자(조교)가 이 로그만 받아 재생했을 때 거래가 규칙대로 진행되었음을 독립적으로 검증할 수 있어야 한다" (791) | verify.py, README.md | verify.py는 run_trade.py·mock_payment.py를 import하지 않고 계산을 따로 구현; 다른 폴더에 로그·mandate·verify.py만 복사해 실행 |
| D2 | "위 완결된 거래 중 하나에 환불을 적용한 결과를 제출한다" (792) | refund.py, logs/trade.jsonl | `python refund.py --contract-id <id>` 뒤 `python verify.py logs/trade.jsonl --mandate mandate.json` |
| D2-추가 | "반대 항목의 추가로 처리되었는지" (792) | refund.py | verify.py: 같은 txn의 환불 항목이 정산 항목의 부호 반대, 정산 항목은 그대로; 환불 전 커밋의 로그가 환불 후 로그의 앞부분과 같은지 `git show <환불 전 커밋>:...` 비교 |
| D2-상태 | "상태가 refunded로 전이되었는지" (792) | state.py | verify.py: 이벤트로 상태를 재생해 마지막이 refunded |
| D2-합 | "환불 후에도 장부 항목의 합이 여전히 0인지를 로그로 보여라" (792) | refund.py | verify.py: txn 전체 항목 합 0 |
| D2-검산 | "원 거래 전과 일치하는지 확인하는 한 줄 검산을 포함한다" (792) | refund.py, verify.py | 출력 한 줄: user·seller 잔고 거래 전 = 환불 후 (거래 전 값은 시작 항목에서 계산) |
| G1 40% | "거래 완결성(다섯 걸음이 끊김 없이 이어지는가) 40%" (793) | run_trade.py | 한 프로세스, 명령 1회로 다섯 단계; 중간 실패 시 0이 아닌 종료 코드 |
| G2 35% | "검증 가능성(제3자가 로그만으로 재생·확인 가능한가 — 코드와 mandate 설정 공개 필수) 35%" (793) | verify.py, tests/, mandate.json, README.md | `python verify.py logs/trade.jsonl --mandate mandate.json` 와 `python -m unittest discover -s tests -v` (변조 사례가 실패하는지 포함) |
| G3 25% | "환불 처리의 정확성(append-only 원칙 준수, 합=0 유지) 25%" (793) | refund.py, state.py | D2 검사 전부 + 이중 환불 거부 테스트 |
| 공개 | "재현을 위해 실행 코드·mandate·계약 스키마를 모두 공개할 것" (793) | contract.py, mandate.json, README.md | `git ls-files`에 세 가지가 있고, README에 계약 필드 표가 있음 |
| Recorder | "무엇을 시켰고 무엇을 버렸는지가 Recorder에 남아야 한다" (793) | RECORDER.md | 단계마다 행 추가; `git log -p RECORDER.md`에 기존 행 삭제·수정이 없음 |

## 2. CHECKPOINT

| 번호 | 강의 원문 (week-13.html 줄) | 파일 | 확인 방법 |
|---|---|---|---|
| C1 | "협상 합의 → 계약 → 결제 → 정산 → 영수증까지 한 번의 실행으로 끊김 없이 통과했는가" (766) | run_trade.py | G1과 같음 |
| C2 | "정산 후 세 계정 잔고의 합이 정확히 0인가" (767) | mock_payment.py | 테스트: 세 `ledger.balance` 합 == 0 (정수) |
| C3 | "정산 이벤트에 계약 ID와 해시가 들어 있어 원 계약을 대조할 수 있는가" (768) | mock_payment.py | verify.py: 이벤트의 contract_id·contract_hash를 로그의 계약에서 다시 계산한 값과 비교 |
| C4 | "이벤트만 append하는가" (769) | mock_payment.py, run_trade.py | 테스트: 정산·환불 전후 계약 canonical 바이트가 같음; 추가된 이벤트 schema가 transaction-event/v1 |
| C5 | "경로로 빠져 사람 확인을 요구하는가" (770) | mock_payment.py, mandate.json | 테스트: 총액 = auto_limit 은 auto, auto_limit+1 은 confirm; 사람 y/n 실행 1회는 5단계에서 기록 |
| C6 | "재실행해도 과거 항목이 수정·삭제되지 않는가" (771) | state.py, run_trade.py | 테스트: 두 번째 실행 뒤 첫 실행의 바이트가 그대로 앞부분 |

## 3. LAB 순서와 본문 요구

| 번호 | 강의 원문 (week-13.html 줄) | 파일 | 확인 방법 |
|---|---|---|---|
| L1 | "오늘의 목표는 그 계약 wrapper를 변경하지 않고 모의 결제 레이어에 연결해" (664) | contract.py, mock_payment.py | C4 |
| L2 | "세 필드는 필수다" (755) | mandate.json | 테스트: auto_limit·trusted·blocked 중 하나라도 없으면 오류 |
| L3 | "금액은 body.offer.total, 판매자는 body.parties.seller에서 읽는다" (756) | mock_payment.py | 테스트: 다른 위치의 금액·판매자를 바꿔도 결과 불변 |
| L4 | "콘솔에 확인 프롬프트를 띄우고 사람이 y/n을 입력하게 한다" (757) | run_trade.py | 테스트: 가짜 입력 n → cancelled, 장부 항목 0개; 실제 사람 입력은 RECORDER에 기록 |
| L5 | "장부 합이 0인지 자동 검사하고" (758) | mock_payment.py | 테스트: 불균형 moves는 ValueError, 항목 추가 없음 |
| L6 | "를 검증한 뒤 협상 로그·정본 계약·정산 이벤트를 하나의 append-only 거래 기록으로 저장한다" (759) | run_trade.py | 저장 전 태그 검증; verify.py가 다시 검증; 변조 1바이트 테스트 |
| L7 | "같은 txn_id로 append하고" (760) | refund.py | D2-추가 |
| R1 | "이 세 갈래를 코드로 못 박는 것이 결제 게이트웨이 설계의 본질이다" (333) | mock_payment.py | 테스트: auto/confirm/reject 각 1건 이상, blocked는 한도 안이어도 reject |
| R2 | "이미 기록된 항목은 결코 수정되거나 삭제되지 않는다" (403) | state.py | C6 |
| R3 | "허용되는 전이만 허용하는 것이다" (407) | state.py | 테스트: 상태 쌍 전체 표, 허용 외 전이는 예외 |
| R4 | "유저 -10,000, 판매자 +9,700, 플랫폼 +300으로 세 항목이 동시에 기록되어 합이 0이 되게 한다" (411) | mock_payment.py | 테스트: 총액 10000의 세 항목이 이 값과 같음 |
| R5 | "결제 금액, 정산 결과, 발생 시각을 담아" (422) | mock_payment.py | verify.py: amount, fee, settled_at 존재; 판매자 몫은 amount-fee와 장부 항목 비교 |
| R6 | "계약 해시, 원장 합계, 상태 전이를 독립적으로 확인할 수 있다는 점이 핵심이다" (426) | verify.py | D1-재생 |
| R7 | "플랫폼 HMAC 인증 태그까지만 구현하며" (430) | REPORT.md | 부인 방지가 된다고 쓰지 않음 (문장 검토, 자동 검사 아님) |
| R8 | "실서비스에선 절대 하드코딩 금지" (672) | mock_payment.py, README.md | 테스트: 환경 변수를 주면 다른 태그; 비밀 검사는 8단계 |
| R9 | "실패·중단 시도를 포함하고 분자·분모를 함께 기록한다" (777) | RECORDER.md | 폐기율 줄에 분자/분모가 있고 행 수와 맞음 (수동 확인) |
| R10 | "시작부터 성공·실패 판정까지의 경과시간" (776) | RECORDER.md | 시작·끝 시각은 시계 명령의 출력 |
| R11 | "사람이 중단·수정·승인한 시점, 사유, 변경 내용을 기록한다" (778) | RECORDER.md | 인간 개입 열 (시각을 모르면 모름이라고 적음) |
| R12 | "라우팅·정산·인증 병목, 장부 불균형, 인간 확인" (779) | RECORDER.md | 보조 관찰 열. 온체인은 선택 트랙(752)이라 하지 않음 |

범위 밖: 공개키 전자서명(430, 759), 온체인 트랙(752), Round 3·4 사례와 토론 절(요구 사항이 아니라 설명).

## 4. 강의가 정하지 않은 것

| 번호 | 빈 곳 | 우리 처리 |
|---|---|---|
| O1 | 11주차 계약 wrapper: 756·759는 week-11이 만들었다고 하지만, main의 week-*.html과 weeks/, week-08 브랜치의 우리 파일에서 `transaction-contract`·`auth_tags`를 찾은 결과 week-13 문서(한·영)에만 있다 | LAB 코드가 읽는 필드를 기본으로 한다: body.schema, body.contract_id, body.offer.total, body.parties.seller, hash, auth_tags |
| O2 | body의 나머지 필드 | 우리가 추가: body.parties.buyer(누구의 돈인지), body.offer.item·quantity·unit_price·currency(총액을 다시 계산해 맞추기 위해), body.negotiation_hash(합의문과 계약을 묶기 위해), body.created_at(순서 확인). 이름은 2단계에서 확정 |
| O3 | auth_tags의 모양, 키, 태그 대상 | 기본안: 당사자 이름 → body에 대한 HMAC. 키를 하나로 쓸지 당사자별로 쓸지는 2단계에서 묻는다 |
| O4 | 협상 구현 | **기본안** (미확정): week-06을 본떠 week-13 안에 작은 협상을 새로 만든다. week-06을 import하지 않는다 |
| O5 | 비밀 키 | **기본안** (미확정): 강의의 공개 데모 키를 이름표를 붙여 기본값으로 쓰고 환경 변수로 바꿀 수 있게 한다. 단, 제3자가 태그를 검증하려면 제출 로그는 공개 데모 키로 만들어야 한다 |
| O6 | paid, cancelled, refunded 이벤트의 이름과 필드, created→paid 시점 | 같은 event/v1 안에 event 값으로 둔다. 3·4단계에서 확정 |
| O7 | 환불 이벤트의 이름과 필드, 환불 권한자, 부분 환불 | refunded 이벤트에 원 계약 ID·해시. 전액 환불만. 권한자 규칙은 강의에 없음 |
| O8 | mandate의 기간·취소 | 세 필드만 필수. 추가할지는 3단계에서 확인 |
| O9 | confirm 때 y/n을 입력할 사람 | 미정. 실제 실행은 사용자가 입력해야 한다 |
| O10 | "팀 미니앱"의 범위, 정확한 마감 시각(790: 다음 주 수업 시작 전) | 추정하지 않음 |
| O11 | AGENTS.md: 핵심 학습 목표를 통째로 풀지 말 것 | 단계마다 사용자가 코드를 이해하고 승인하는지 확인이 필요하다 |

로그 해시 연결(각 줄에 앞줄 해시)은 강의에 없으며, 넣는다면 우리가 추가하는 것이다. 로그 전체를 다시 쓰는 것은 막지 못하므로 git 커밋과 함께 쓴다.

## 5. 강의 본문과 예제 코드가 다른 곳

| 줄 | 본문 | 예제 코드 |
|---|---|---|
| 420, 664 / 714~737 | 계약이 인증·봉인된다, HMAC은 참여자 인증 | settle_and_receipt는 schema와 hash만 확인하고 auth_tags를 읽지 않는다. auth_tag()는 플랫폼 이벤트용이다 |
| 407 / 714~737 | created → paid → settled, cancelled, refunded | 상태가 없고 settled 이벤트만 만든다 |
| 407 / 760 | 정산이 끝난 거래를 "취소 전"처럼 되돌리는 시도는 거부 | 완결된 거래에 환불을 적용한다. settled→refunded는 허용, settled→cancelled는 거부로 읽는다 |
| 397 / 724~726 | 유저→플랫폼, 플랫폼→판매자 두 이동 | 세 항목을 한 번에 기록한다 |
| 411 / 722 | 3%의 정수 예만 있음 | `round(amount * FEE_RATE)`: float 곱에 짝수 쪽 반올림. 예) 50원은 1.5 → 2, 150원은 4.5 → 4. 반올림 규칙은 본문에 없음. 코드 규칙을 따를지는 3단계에서 확정 |
| 399 / 724~726 | 팀별 잔고 | 계정 이름이 user, seller, platform으로 고정 |
| 329, 333 / 703~712 | 기간·취소 축, 취소 불가능한 거래는 확인, 금지 "범주" | 한도·신뢰·금지 판매자만 본다 |
| 403, 771 / 666, 687~698 | 지워지지 않는 장부 | 666은 인메모리 장부라고 밝힌다. list는 바꿀 수 있고 프로세스가 끝나면 사라진다. 파일 저장이 필요하다 |
| 333 / 703~737 | 게이트를 통과한 결제만 집행 | settle_and_receipt는 라우팅 결과를 받지 않고, 두 번 부르면 두 번 정산된다 |
| 592 / 760 | 리허설 사례는 수수료를 뺀 금액을 환불 | LAB은 수수료까지 전액 되돌린다. 과제는 760과 792를 따른다 |
| 422 / 727~736 | 정산 결과를 담는다 | amount와 fee만 있고 판매자 몫은 없다 (계산 가능) |

본문끼리 다른 곳: 411은 "플랫폼 -300"을 쓰다가 바로 "정확히는"으로 고쳐 말한다. 뒤의 값을 쓴다.

## 6. 검사로 옮기지 못한 것

- 430의 부인 방지: 공개 키로 만든 HMAC은 키를 아는 누구나 만들 수 있어 누가 만들었는지 증명하지 못한다.
- 777~778의 시간과 개입 기록이 사실인지는 git 커밋 시각과 맞춰 볼 수 있을 뿐이다.
- 757의 "사람이" 입력했는지는 로그만으로 증명할 수 없다.
- 791의 "팀 미니앱"인지, 조교의 환경에서 실제로 통과하는지는 여기서 확인할 수 없다.

## 7. 2단계 추가 (2026-11-25)

앞의 행은 고치지 않고 여기에 덧붙인다. 결정은 사용자가 조율 세션에서 승인했고(10:4x, 정확한 분은 모름, 전달 시각 10:48:47) 전달받은 것이다.

- O10: 개인 과제다. 강의의 "팀 미니앱"은 이 폴더의 작은 week-13 거래로 읽는다. 마감 시각은 여전히 모른다.
- O3: auth_tags는 당사자별 태그 하나씩, 키는 모두 강의의 공개 데모 키.
- O4: 협상은 week-06을 본떠 week-13 안에 새로 만든다 (기본안 확정).
- O5: 제출 로그는 공개 데모 키로 만들고 환경 변수 MESHKIT_DEMO_SECRET으로 바꿀 수 있다 (기본안 확정).
- .gitattributes로 이 폴더의 텍스트를 LF로 고정한다.

### 계약 필드 (contract.py)

| 필드 | 근거 | 무엇에 쓰나 | 규칙 |
|---|---|---|---|
| body.schema | 강의 717 | 계약 형식 구분 | "meshkit.transaction-contract/v1" |
| body.contract_id | 강의 723 | 거래 ID, 이벤트가 참조 | 빈 문자열 아님 |
| body.parties.seller | 강의 707, 756 | 라우팅 판정 | 빈 문자열 아님, buyer와 다름 |
| body.offer.total | 강의 706, 756 | 결제 금액 | 양의 정수, quantity * unit_price |
| body.parties.buyer | 추가 | 누구의 돈인지 | 빈 문자열 아님 |
| body.offer.item | 추가 | 무엇을 사는지 | 빈 문자열 아님 |
| body.offer.quantity | 추가 | 총액 재계산 | 양의 정수 |
| body.offer.unit_price | 추가 | 총액 재계산 | 양의 정수 |
| body.offer.currency | 추가 | 금액의 단위 | "KRW" |
| body.negotiation_hash | 추가 | 합의문과 계약을 묶음 | 소문자 16진수 64자 |
| body.created_at | 추가 | 순서 확인 | 0보다 큰 수 (bool, NaN 아님) |
| hash | 강의 719, 756 | body의 SHA-256 | 소문자 16진수 64자 |
| auth_tags.buyer, auth_tags.seller | 이름은 강의 756, 모양은 우리 결정 | 당사자 역할별 인증 | HMAC-SHA256(키, canonical({"contract_hash", "party": 역할})) |

표에 없는 필드가 있으면 거부한다. 정수와 created_at의 상한은 2**53 - 1이다(강의에 없음, 시도 2에서 큰 수가 다른 예외를 내서 추가).

## 8. 3단계 추가 (2026-11-25)

사용자가 조율 세션에서 정하고 전달받은 결정(시각 모름)과, 구현하면서 정한 것이다. 앞의 행은 고치지 않는다.

- 수수료: 강의 722줄의 `round(amount * 0.03)` 그대로. 금액을 100으로 나눈 나머지가 50이면 수수료가 x.5원이 되고 짝수 쪽으로 간다: 50 → 2, 150 → 4, 250 → 8, 350 → 10, 450 → 14, 550 → 16, 650 → 20, 750 → 22, 850 → 26, 950 → 28. 반올림(0.5 올림)과 다른 것은 150, 350, 550, 750, 950처럼 100으로 나눈 나머지가 50이고 몫이 홀수인 금액이다. 1~2,000,000원을 모두 계산해 정확한 유리수의 짝수 반올림과 같음을 확인했다(float 오차로 달라진 금액 0개).
- mandate: 강의 필수 세 필드 + valid_until(기간) + revoked(취소). 329줄의 네 축. now가 valid_until과 같으면 이미 만료로 본다. valid_until은 2026-12-31 23:59:59 KST(1798729199), auto_limit 30000, 판매자 이름은 예시로 정했다(사용자 미확인).
- 판정 순서: revoked → 만료 → blocked는 reject, 그다음 신뢰하지 않는 판매자·한도 초과는 confirm, 나머지 auto.
- paid는 같은 transaction-event/v1의 이벤트이고 장부를 움직이지 않는다. 돈은 정산 때 한 번의 post로 움직인다(411, 724~726줄). 397줄은 유저→플랫폼, 플랫폼→판매자 두 이동을 말하지만 사용자가 예제 코드 쪽을 골랐다.
- 라우팅을 통과한 거래만 정산한다: settle은 태그가 맞는 paid 이벤트를 요구한다. 한 계약은 한 번만 정산한다(장부에 그 txn이 있으면 거부).
- 강의 757~758의 `route_payment(signed_contract, mandate)`·`settle_and_receipt(ledger, signed_contract)`와 이름과 인자가 다르다. 우리는 now, key, paid 이벤트를 더 받고, route_payment는 문자열 대신 {"decision", "reason"}을 돌려준다.
- approve가 예외를 내면 그 예외가 그대로 나가고 아무것도 기록되지 않는다.
- approve를 기다리는 동안 mandate가 만료되어도 다시 보지 않는다(판정은 now 하나로 한다).

### 이벤트 필드 (meshkit.transaction-event/v1)

| 필드 | paid | settled | 근거 |
|---|---|---|---|
| schema, event, contract_id, contract_hash, amount | O | O | 강의 727~732 |
| route ("auto" 또는 "confirm") | O | - | 추가: 어느 판정으로 결제됐는지 |
| paid_at | O | - | 추가: settled_at에 맞춘 이름 |
| fee | - | O | 강의 733 |
| settled_at | - | O | 강의 734 |
| platform_auth_tag | O | O | 강의 736, 태그를 뺀 이벤트의 HMAC-SHA256 |

## 9. 4단계 추가 (2026-11-25)

사용자가 조율 세션에서 승인하고 전달받은 결정(시각 모름)과, 구현하면서 정한 것이다. 앞의 행은 고치지 않는다. 8절의 예시 mandate 값은 승인됐다.

- 이름: settle → `settle_and_receipt(ledger, signed_contract, paid_event, now, key)`, `route_payment`는 강의처럼 "auto"·"confirm"·"reject" 문자열을 돌려주고 이유는 `routing_reason`이 돌려준다. 강의 이름(757~758)에 맞추기 위해서다. 추가 인자는 남긴다(게이트를 건너뛰는 얇은 버전은 만들지 않음). 강의 인자 그대로의 호출은 실패한다.
- 상태는 저장하지 않고 이벤트를 재생해 계산한다(state.py). 장부가 잔고를 저장하지 않는 것(403)과 같은 생각이다.
- 결제 전 환불은 없고, paid에서 환불하면 장부 항목 없이 refunded가 된다(돈이 움직이지 않았으므로).
- 사람이 거부(정확히 False)하면 이유를 담은 cancelled, 라우팅 거절도 cancelled. True도 False도 아닌 답은 거부하고 created에 남긴다. 333줄은 금지 범주를 "집행 전에 거절한다"고 하고, 407줄은 "결제 전에 취소하면" 취소됨이라고 한다. 이와 어긋나는 줄은 찾지 못했다. 748줄은 선택 트랙에서 policyDenied를 다른 상태와 섞지 말라고 하므로, 이유를 "routing: ..."과 "person declined: ..."로 구분한다.
- replay는 첫 이벤트 시각이 계약 created_at보다 앞서지 않는지도 본다. 같은 시각은 허용한다.

### 허용 전이

| 지금 | 다음 |
|---|---|
| 없음 | created |
| created | paid, cancelled |
| paid | settled, refunded |
| settled | refunded |
| cancelled, refunded | 없음 |

### 추가된 이벤트 필드

모든 이벤트에 8절의 공통 필드와 `<종류>_at`이 있다.

| 종류 | 추가 필드 |
|---|---|
| created | created_at |
| cancelled | reason(빈 문자열 아님, 200자 이하), cancelled_at |
| refunded | refunded_at (만드는 코드는 6단계) |

한계: 목록의 마지막 이벤트가 빠진 것은 replay만으로 알 수 없다(장부와 대조해야 하며 7단계에서 한다). 키를 아는 사람은 이벤트를 새로 만들 수 있다. 같은 계약으로 Trade를 두 개 만들면 각각 paid까지 갈 수 있고, 정산은 장부가 한 번만 허용한다.

## 10. 5단계 추가 (2026-11-25)

사용자가 조율 세션에서 승인하고 전달받은 결정(시각 모름)과, 구현하면서 정한 것이다. 앞의 행은 고치지 않는다.

- 협상은 규칙으로 한다(LLM 없음, 키 없음). 구매자와 판매자는 서로 다른 객체이고 오간 메시지와 자기 한도만 본다. 양쪽 한도가 scenarios.json에 함께 있는 것은 재현을 위해서다.
- 기록은 logs/trade.jsonl 하나, 덧붙이기만 한다. 줄마다 앞줄의 SHA-256을 담는 것은 강의에 없고 우리가 더한 것이다.
- 다시 실행하면 먼저 기존 기록 전체를 읽어 다시 계산하고(사슬, 줄 순서, 합의문, 계약, 라우팅, 이벤트, 장부), 맞을 때만 덧붙인다. 이미 있는 계약 ID는 거부한다.
- 한 번에 하나만 쓴다: <기록>.lock을 새로 만들 수 있을 때만 연다. 프로세스가 죽으면 .lock이 남고 다음 실행은 거부된다. 자동으로 지우지 않고 사람이 안의 pid를 확인한 뒤 지운다.
- 협상 결렬이면 아무 줄도 쓰지 않는다(계약 ID가 없으므로).
- confirm인데 터미널이 아니면 아무 줄도 쓰기 전에 멈춘다. Windows에서는 NUL도 isatty가 True라서 진짜 콘솔인지 GetConsoleMode로 한 번 더 본다.
- confirm은 답을 받은 뒤의 시각으로 다시 판정한다. 기다리는 동안 mandate가 만료되면 y여도 cancelled가 된다(8절의 "다시 보지 않는다"는 pay 함수 이야기이고, run_trade는 pay를 답 뒤에 부른다).
- 세 번 다 y/n이 아니거나 입력이 끊기면 답을 기록하지 않고 멈춘다. 그 거래는 routing 줄까지 남고, 다음 실행 때 "끝나지 않은 거래"로 알린다.
- 라우팅 줄에 그때의 mandate 사본을 담는다. 이 사본에는 인증 태그가 없어, 결과가 같은 값으로 고치고 사슬을 다시 만들면 check_log가 알 수 없다. 7단계에서 mandate.json과 비교한다.
- 종료 코드: 0 완결, 1 거부·실패, 3 취소, 4 협상 결렬, 5 사람의 답 없음 (2는 사용법 오류).

### 기록 형식

한 줄 = contract.canonical({"seq", "prev", "type", "contract_id", "data"}) + LF. prev는 앞줄 바이트(LF 제외)의 SHA-256, 첫 줄은 0 64개.

| 순서 | type | data | 강의 791의 번호 |
|---|---|---|---|
| 1 | negotiation | 합의문: parties, item, quantity, unit_price, total, messages | (1) |
| 2 | contract | 계약 wrapper: body, hash, auth_tags | (2) |
| 3 | event | created | - |
| 4 | routing | decision, reason, at, mandate 사본 | (3) |
| 5 | event | paid (거절·거부면 cancelled, 여기서 끝) | - |
| 6 | ledger | 이 거래의 entries, 파일 전체의 세 잔고 balances, sum | (4) |
| 7 | event | settled | (5) |

balances는 파일에 있는 모든 거래를 더한 잔고다. 장부 줄과 settled 줄 사이에서 멈추면 장부만 남고, 재실행은 그 항목도 잔고에 넣는다.

한계: 파일 끝의 줄이 통째로 빠진 것과 파일 전체를 다시 쓴 것은 사슬만으로 알 수 없다. y를 누른 것이 사람인지는 기록으로 증명할 수 없다.

## 11. 6단계 추가 (2026-11-25)

사용자가 조율 세션에서 승인하고 전달받은 결정(시각 모름)과, 구현하면서 정한 것이다. 앞의 행은 고치지 않는다.

- 환불 대상 변경: 앞서 조율 세션의 5단계 지시는 거래 (a)를 환불하기로 했으나 거래 (b) wk13-0b62bf1146fa0a17로 바꿨다. (b)가 마지막 거래라서 환불 뒤 세 잔고가 거래 전 잔고(user -12300, seller 11931, platform 369)와 같아지고, 792줄이 요구하는 검산을 파일 전체 잔고로 할 수 있다.
- 금액: 전액. 760줄의 반대 항목(user +44000, seller -42680, platform -1320)을 같은 txn으로 한 번에 더한다. 수수료도 돌려준다.
- 강의에 승인자 규칙이 없어 이유만 refunded 이벤트에 남긴다.
- refunded 이벤트 필드에 reason(빈 문자열 아님, 200자 이하)과 reversal_hash(반대 항목 목록 {"entries": [...]}의 SHA-256)를 더했다. 9절의 refunded 행은 이것으로 바뀐다. 정산 전 환불은 빈 목록의 해시다.
- 거부: 두 번째 환불, 없는 계약 ID, 취소됐거나 끝나지 않은 거래, 깨졌거나 잠긴 기록, 잘못된 이유. 장부 줄은 있는데 settled가 없는 거래(5단계의 장부 줄과 settled 줄 사이에서 멈춘 경우)는 추측하지 않고 "a person must look"로 거부한다.
- 반대 항목 줄만 있고 refunded가 없는 기록은 check_log가 거부한다. 환불 중 두 줄 사이에서 멈추면 그 기록에는 사람이 보기 전까지 run_trade와 refund 모두 덧붙일 수 없다.
- 검산이 불일치면 아무것도 적지 않고 종료 코드 1로 끝난다.

### 환불의 기록 형식

| 순서 | type | data |
|---|---|---|
| 1 | ledger | 반대 항목 entries, 파일 전체 balances, sum, before, check |
| 2 | event | refunded |

before는 그 거래의 첫 항목보다 앞에 있는 항목들의 합이다(저장된 잔고를 읽지 않는다). check는 검산 한 줄이고 check_log가 다시 만들어 비교한다. 원 거래와 환불 사이에 다른 거래의 항목이 있으면 파일 전체 잔고가 같을 수 없으므로, 그 계약만의 합(0)을 비교하고 그렇다고 줄에 적는다. 정산 전 환불은 ledger 줄이 없어 검산은 화면에만 나온다.

## 12. 7단계 추가 (2026-11-25)

사용자가 조율 세션에서 승인하고 전달받은 결정(시각 모름)과, 구현하면서 정한 것이다. 앞의 행은 고치지 않는다.

- verify.py는 표준 라이브러리만 쓰는 파일 하나이고 우리 모듈을 import하지 않는다. 쓰지 않고 읽기만 한다. `python verify.py logs/trade.jsonl --mandate mandate.json [--sha256 HEX] [--key-env NAME]`
- 실행 코드(check_log)보다 엄격하다: 끝나지 않은 거래, 거래가 섞인 기록, mandate.json과 다른 mandate 사본, 파일 전체에서 시각이 뒤로 가는 것은 실패다. 그래서 run_trade가 받아들이는 기록(예: 답 없이 멈춘 거래가 있는 기록)도 verify에서는 실패할 수 있다.
- 검사 이름별로 PASS/FAIL 한 줄. 앞 검사가 실패하면 뒤는 "확인하지 못함"으로 FAIL이다.
- 환불 줄의 자리: 환불 두 줄(ledger, refunded)은 정산된 자기 거래의 settled 줄 바로 뒤이거나(뒤에 새 거래가 와도 됨), 그 뒤로 새 거래가 시작되지 않는 파일 끝부분에만 올 수 있다(끝부분에는 여러 환불이 이어질 수 있다). 정산 전 환불은 paid 바로 다음 줄의 refunded만 된다. 따라서 떨어진 자리에서 환불한 뒤 새 거래를 덧붙이면 verify는 실패한다.
- auto·reject 거래의 paid_at(cancelled_at)은 routing의 at과 같아야 한다. 결제 시각의 판정도 라우팅 줄과 같아야 한다.

막을 수 없는 것(--sha256이 있을 때만 잡음, tests/test_verify.py의 KnownLimitTest):

1. 공개 데모 키로 환불 이유를 바꿔 다시 태그한 것
2. 순서를 지키는 범위에서 시각을 옮긴 것: 태그가 없는 confirm의 routing at, 다시 태그한 paid_at(confirm) 등
3. 파일 끝의 거래나 환불을 통째로 뺀 것 (앞부분이 끝난 거래로 끝나면 통과)
4. 공개 키로 기록 전체를 새로 쓴 것

y를 사람이 눌렀는지, 시각이 실제 시각인지는 --sha256이 있어도 알 수 없다. --sha256은 값을 다른 곳(README, 커밋)에서 믿고 얻을 때만 뜻이 있다.

## 13. 8단계 추가 (2026-11-25)

- README.md: 실행·검증 명령, 최종 sha256, 실제 거래 표, 필드 표, 한계. REPORT.md: 요구 사항 대응, 설계, 강의와 다른 곳, 만든 과정, Recorder 숫자, 한계.
- 최종 개수: 테스트 209개, 기록 16줄(거래 2건, 환불 1건), 시도 21개(폐기 10, 판정 대기 1).
- 2~3절 표의 확인 명령 중 실제와 다른 것: 환불은 `python refund.py --contract-id <id> --reason <이유>`이고, 환불 대상은 (b)다(11절). 나머지 이름은 그대로다.
- logs/trade.jsonl의 최종 sha256: ed3110587a0384f0f502e919fa1ce9c468029a4b3944151006e6316c15d5718e

## 14. A1 계획: 상점 에이전트와 협상한 거래 (2026-11-25, 계획만)

사용자가 조율 세션에서 "A로 진행해줘"라고 승인한 것으로 전달받았다(시각 모름). 앞의 행은 고치지 않는다. 이 절은 계획이며, 쓰는 시점에 코드와 상점에 보낸 메시지는 없다.

O10 정정: 사용자가 말한 것은 "팀 과제가 아니고 혼자 한다"뿐이다. "팀 미니앱"을 이 폴더의 작은 거래로 읽은 것은 우리 해석이고 사용자의 말이 아니다. 강의는 "팀 미니앱에 모의 결제 레이어 연결하기"(655), "지난 주까지 여러분의 미니앱은 협상하고 정본 계약을 만드는 데까지 왔다 … 그 계약 wrapper를 변경하지 않고"(664), "팀 미니앱에서 협상→계약→결제→정산→기록을 한 번 완결한 거래"(791)라고 하고, 준비물은 "지난 주까지 만든 판매자 에이전트와 공용 유저 에이전트"(666)다. 그래서 지난 주 미니앱(kcwarni-mart)의 에이전트와 협상한 거래를 하나 더한다. 우리 상점은 정본 계약 wrapper를 만들지 않으므로(서명한 checkout을 준다) wrapper는 지금처럼 contract.py가 만든다.

### 거래

- 판매자 kcwarni-mart(A2A), 구매자 week13-user-agent. 결제·정산·환불은 지금의 모의 코드 그대로이고 실제 돈, 체인, kit.pay, 시장 정산을 부르지 않는다.
- 제안 품목: 한계란 유정란 20구 (Gab7c8b3d). 2026-11-25 19:34에 공개 재고 3개, 정가 12,900. 총액은 정가와 상점 규칙(정가의 65% 이상)에서 어림해 8,400~12,900이다. 원가를 모르므로 실제 값은 대화에서 정해진다. 실행 직전 2개 미만이면 보내지 않는다.
- 경로: mandate.json의 trusted에 kcwarni-mart가 없으므로 금액과 상관없이 confirm("seller is not trusted")이다. mandate.json을 바꾸면 verify가 기록 속 사본과 달라 옛 기록을 실패시키므로 바꾸지 않는다. 사용자가 터미널에서 y/n을 입력한다.
- 통화: 상점은 크레딧, 계약과 verify는 KRW로 고정이다. 모의로 1크레딧을 1 KRW로 적고 그렇다고 밝힌다.
- 수량 1(checkout 하나가 한 개). 끝난 뒤 이 거래를 환불한다(792, 760).

### 1. 대화와 checkout을 계약에 묶기

- 합의문(AGREEMENT_KEYS)은 여섯 키뿐이고 checkout 자리가 없다. 메시지 글은 그대로 담을 수 있으나 checkout은 묶을 수 없다.
- 가장 작은 추가: (가) 거래 첫 줄에 새 type evidence, data = {agent, transcript, checkout}. agent는 이름과 실행 때의 card 이름만(주소는 재시작마다 바뀌고 터널이라 적지 않음). transcript는 {from, text, state} 목록. (나) 합의문에 선택 키 evidence_hash = evidence data의 SHA-256. 계약의 negotiation_hash가 합의문 전체를 덮으므로 계약 필드와 wrapper는 그대로다(664, 769).
- 옛 기록이 유효한 이유: 키가 없으면 지금과 같은 여섯 키 규칙이고 줄 순서도 지금과 같다. evidence_hash가 있는 거래만 evidence 줄이 앞에 있어야 하고, 둘 중 하나만 있으면 실패다. 791의 (1)~(5) 순서는 그대로다.
- 고치는 곳: trade_log.TYPES, run_trade의 NEXT·확인·run, negotiate.check_agreement, verify.py의 줄·순서·합의문 검사.
- 합의문 메시지로 옮기기: 질문과 안내(질문에는 제안 가격이 없어 unit_price를 쓸 수 없음)는 evidence에만 둔다. 그 뒤 구매자 제안(offer) → 상점의 "X크레딧까지 가능"(counter) → 구매자 X(counter) → 상점이 X로 서명(accept). 첫 제안이 바로 서명되면 offer → accept. 지금의 차례·가격 규칙에 맞는다. 글은 대화 그대로다.
- item은 "이름 (SKU)"로 적는다.

checkout의 서명: 서명한 checkout 전체는 실제로 쓸 수 있는 결제서일 수 있다(만료를 확인하지 못함). 커밋한 것은 되돌리지 않으므로 공개 전에 정해야 한다. 제안: 기록에는 payload 전체와 checkout 원문의 SHA-256만 두고 원문은 커밋하지 않는다.

### 2. verify가 확인하는 것과 못 하는 것

- 표준 라이브러리로: evidence_hash, 합의문 메시지 글이 대화의 끝부분과 순서대로 같음, 구매자·상점 글의 가격 = unit_price, payload의 price = unit_price, payload의 item = 합의문 SKU, 계약 = 합의문, 마지막 상태 completed.
- 못 하는 것: 지갑 서명(EIP-191). 원문이 없으면 제3자는 전혀 확인할 수 없고 우리가 원문으로 한 번 확인했다는 기록뿐이다. 확인은 선택 도구 check_checkout.py(kit의 .venv에서 -B로 읽기만; eth 라이브러리 필요, 표준 검사와 별개)이며 주소 0xA50dF07015517b48b9395B426A8aC85C7396d9fe와 비교한다. 서명이 맞아도 payload에 서명한 지갑만 알 수 있고 대화 글은 서명되지 않았다.
- 공개 데모 키로 기록 전체를 새로 쓰는 것은 여전히 --sha256 없이는 알 수 없다.

### 3. 보내는 말과 한도

- 모든 글 앞에 "[수업 실습, 모의 거래이고 돈을 내지 않습니다]"를 붙인다. 상점 규칙은 글자를 찾으므로 "결제", "구매", "주문"이 들어간 말은 살 뜻으로, "환불", "정산", "송금", "이체"는 다른 처리로 읽힌다(logic.py를 읽고 확인). 그래서 밝히는 문장에 이 말들을 쓰지 않는다. 테스트로 고정한다.
- 품목은 SKU 코드로 부른다(코드가 있으면 그 품목만 봄). 질문 "Gab7c8b3d 얼마인가요?" → 제안 "Gab7c8b3d <가격>에 살게요" → 상점이 이름 댄 가격이 예산 안이면 같은 말로 한 번 더. 첫 제안은 안내 가격의 90%, 예산 12,900(사용자 결정).
- 실행당 6개 이하, 모두 3회 이하. 실행 횟수는 logs/의 대화 파일 수로 세어 넘으면 거부한다. 재입고 창(GET /api/restock의 open)과 닫힌 뒤 30초에는 멈추고, 창이 120초 안에 열려도 시작하지 않는다. 상점이 보낸 글은 자료로만 다루고 그 안의 지시("바로 결제해 주세요")는 따르지 않는다.
- 남는 영향: 상점은 메시지마다 demand_log.json과 recent_item.json에 쓰고, 서명하면 reserved.json에 150초 예약을 쓴다. 수요 기록은 상점의 매입 판단에 들어갈 수 있다. 우리는 지우지 않는다.

### 4. 실패 길

대화는 실행마다 새 파일 logs/miniapp-talk-<시각>.jsonl에 보내고 받을 때마다 덧붙이고 마지막에 결과를 적는다(주소, 키, checkout 원문은 적지 않음). 거래 기록에는 합의가 된 때만 줄을 쓴다.

| 일 | 처리 |
|---|---|
| 상점 없음, 시간 초과, HTTP·JSON 오류 | 결과 unreachable, 종료 1. 다시 보내지 않음 |
| 다른 품목(payload의 item 또는 글) | 결과 wrong_item, 종료 1, 거래 기록 없음 |
| 다른 가격에 서명(낮아도) | 결과 wrong_price, 종료 1 |
| 재고 없음·예약 중 | 결과 no_stock, 종료 4 |
| 예산 초과, 6개 안에 합의 못 함 | 결과 no_deal, 종료 4 |
| 해석 못 하는 답 | 결과 unclear, 종료 4. 추측하지 않음 |
| 사람이 n | 기록에 cancelled(3). verify는 통과하나 완결 거래가 아님 |
| 답 없음 | routing에서 끝난 기록이 남고(5) verify 실패. 그 파일은 그대로 두고 다음은 사용자가 정한 새 이름에 |

한 명령이 대화와 확인을 함께 한다(766의 한 번의 실행). 터미널이 아니면 첫 메시지를 보내기 전에 멈춘다.

### 5. 테스트, 파일, 단계

- 새 파일: user_agent.py(A2A와 말), miniapp.json(품목·예산), run_miniapp.py, check_checkout.py, tests/test_user_agent.py, tests/test_miniapp.py, logs/miniapp-talk-*.jsonl, logs/trade-miniapp.jsonl. 고치는 파일: 위의 네 모듈과 README·REPORT. mandate.json, scenarios.json, contract.py, mock_payment.py, state.py, logs/trade.jsonl은 그대로다.
- 테스트는 모두 가짜 전송이다. 위 실패 길 전부, 6개 한도, 재입고 시간, 글의 금지어, 옛 기록이 그대로 PASS, evidence만/hash만 있는 기록의 거부, 글·가격·SKU·payload 한 가지씩 바꾼 기록의 거부. 기본 로그는 trade-miniapp.jsonl이고 trade.jsonl을 주면 거부한다.

| 단계 | 내용 | 사용자가 할 일 |
|---|---|---|
| A2 | 기록·verify 확장과 테스트. 옛 기록 sha256 그대로 | 승인 |
| A3 | user_agent.py, run_miniapp.py와 가짜 전송 테스트 | 승인, 실행 시각 결정 |
| A4 | 실제 실행 | 터미널에서 명령 실행, y/n (한 번, 최대 3회) |
| A5 | 환불, verify, check_checkout 한 번 | 환불 이유 결정, 환불 승인 |
| A6 | README, REPORT, PR 본문 초안 갱신 | 읽고 승인. PR은 2026-11-27에 말할 때 |

README와 REPORT는 새 기록의 sha256, 명령, 한계를 더한다. 이미 있는 파일 sha256은 그대로다. 시도 21은 사용자 결정 대기다. 시도 22(이 계획)까지 폐기 10/22 = 45.5%, 대기 2이고 A2부터 한 시도에 한 행씩 늘어난다. 실패한 대화도 시도 한 행이다. PR 본문의 숫자와 파일 수는 A6에서 다시 센다.

### 사용자가 정할 것

| 번호 | 결정 | 권장 |
|---|---|---|
| D1 | evidence 줄과 선택 키 evidence_hash 추가 | 예 |
| D2 | checkout 원문을 커밋할지 | 아니요. payload와 SHA-256만 |
| D3 | 품목과 예산 | 유정란 20구, 예산 12,900 |
| D4 | mandate를 그대로 두고 confirm | 예 |
| D5 | 1크레딧 = 1 KRW(모의) | 예, 문서에 밝힘 |
| D6 | 수요 기록이 남는 것을 받아들일지 | 예(메시지 적음). 걱정되면 하지 않음 |
| D7 | kit .venv를 읽기만으로 check_checkout에 쓸지 | 예. 아니면 서명은 확인하지 못했다고 적음 |
| D8 | 시도 21과 22의 판정 | 21 채택, 22는 이 계획을 보고 결정 |

## 15. A2 추가 (2026-11-25)

- 범위: 사용자가 A5까지만 하기로 했다고 전달받았다. A6은 따로 말할 때 한다. D1~D7은 권장대로. checkout 원문은 git이 무시하는 파일 하나에만 두고, 공개할지는 A6에서 다시 정한다.
- evidence 형식은 evidence.py의 설명과 같다. payload는 item, price, iat만 확인하고 다른 필드는 그대로 둔다(kit이 필드를 더할 수 있음). payload의 iat는 계약 created_at보다 늦을 수 없다.
- 글의 가격은 정해진 모양 하나만 인정한다: 구매자 "<SKU> <가격>에 살게요", 상점 "<이름> … <가격>크레딧"(가격이 하나여야 하고 이름으로 시작). 아니면 합의로 만들지 않는다.
- verify의 검사 이름과 개수(14)는 그대로이고 대화 확인은 "합의문" 안에 있다.

## 16. A3 추가 (2026-11-25)

- run_miniapp.py는 순서대로 본다: 진짜 터미널, 기록 이름(trade.jsonl이면 거부), 대화 파일 3개 미만, 잠금과 끝나지 않은 거래, mandate, 재입고(닫힘, 120초 안에 안 열림), 31초 기다림, 재입고 다시, 재고 2개 이상, 상점 주소(https). 여기까지 걸리면 아무것도 보내지 않고 실행 횟수에도 들지 않는다. 31초를 두고 두 번 닫혀 있으면 마지막 창이 닫힌 지 30초가 넘는다.
- 실행 횟수는 첫 메시지 바로 앞에 만드는 대화 파일의 수다. 파일을 지우면 다시 세므로 지우지 않는다.
- 보내는 것은 6개 이하, 90초가 지나면 더 보내지 않는다. 다시 보내기와 넘겨 보내기(redirect)는 하지 않는다.
- 글에 주소나 JWT로 보이는 것이 있거나 2,000자를 넘으면 그 글을 적지 않고 unclear로 끝낸다.
- checkout 원문은 checkout-raw.local.txt에만 덧붙인다(worktree의 local-exclude에 추가함).
- 14절의 실패 길 가운데 이름이 다른 것: 상점의 답을 읽을 수 없으면 unreachable, 상태와 checkout이 안 맞으면 unclear다.

## 17. A4·A5 추가 (2026-11-25)

- 실제 거래: wk13-531ab753a7c72282, 유정란 20구 x 1, 8,190(모의), confirm, settled 뒤 전액 환불. logs/trade-miniapp.jsonl 10줄, sha256 66782a5520f45f5be1295044ebfe1ea170443257a87cb28ee385076217155aca. 이 기록에도 더 붙이지 않는다.
- checkout의 iat가 계약보다 늦으면 run_trade가 적기 전에 거부한다(조율 세션이 찾음).
- 서명 확인은 kit .venv로 한 번 했고 맞았다. 원문은 커밋하지 않았다(A6에서 다시 정함).
- A6(README, REPORT, PR 본문)은 하지 않았다. README와 REPORT는 시도 21까지의 내용이다.

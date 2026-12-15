# 협상과 고객 기억

협상 코어는 합성 페르소나 연구에서 반복된 용도를 **상품 형태를 확인할 질문**으로 활용한다. SQLite의 작은 용도 사전이 비빔밥·덮밥·떡볶이 등 한국어 표현을 상담 범주로 연결한다. 새 고객의 가격은 고객이 밝힌 예산, 현재 상품·수량·기한, 실제 재고와 입고 비용을 기준으로 정한다. 고객 이력은 검증된 구매의 SKU·용도만 요약하며, 문의에 맞는 상품끼리 가치가 같은 경우 이를 먼저 제안한다. [페르소나 근거](research/results/food_fit_audit.json) · [용도 사전](shop/intent.py)

## 협상 정책

- 고객 조건을 `request`로 받는다. 필요한 구분이 빠졌으면 짧은 질문 하나를 보낸다. 예를 들어 비빔밥에서 완제품인지 조리 재료인지 먼저 확인한다. 질문 당시 기록한 수량·예산·기한을 다음 응답에 이어 쓴다.
- 가격은 기준가·소폭 할인·예산 일치 후보를 실제 정산 확률과 수수료·재고 가치로 비교한다. 표본이 적으면 명시된 조건 안에서 기본 정책을 쓴다. 합의 전 `counter`에는 최대 두 번 양보하고, 한 번에 직전 가격의 최대 5%, 기준가 대비 총 15% 이내를 적용한다. 재고의 남은 가치와 수수료를 반영해 손해가 나면 재견적을 검토한다.
- `accept`는 현재 유효한 제안의 ID와 같은 경우에만 재고 한 단위를 예약한다. 같은 메시지를 재시도해도 한 번만 예약하고, 둘 이상의 고객이 동시에 수락하면 한 건만 성공한다. 수량이 여러 개면 앞선 단위의 정산을 확인한 뒤 다음 단위를 처리한다.
- 발급 후에는 기존 서명 checkout을 재사용한다. 송신 여부가 불분명하면 원래 작업과 거래를 대조한다. 명시적 거절은 가격별 결과에 한 번 기록한다. 정산은 확인된 영수증과 원래 작업이 맞을 때만 구매 기억과 성공 결과로 연결한다.

## 공식 forge 도구와 연결

시장 I/O를 맡은 에이전트가 공식 카드를 읽고 `forge_tool`로 A2A 응답과 정산 확인 도구를 만든다. 정규화한 데이터를 [협상 어댑터](shop/negotiation_bridge.py)로 넘겨 정책을 재사용할 수 있다. 도구 프로세스는 독립 모드로 시작하므로 `sys.path`에 해당 에이전트 작업 폴더를 추가하고, `.runtime/negotiation`만 SQLite 쓰기 권한으로 선언한다. 오프라인 fixture가 공식 runner에서 이 경계를 검증한다.

도구 테스트는 `fixture_packet()`을 그대로 사용하면 필드 누락 없이 정상 협상 호출을 확인할 수 있다. `input_fields()`는 라이브 어댑터가 정규화할 필드를 반환한다. [실행 호스트](kit_host.py)는 Windows에서 자식 도구의 출력이 없는 경우를 빈 스트림으로 전달해 공식 키트가 정상 실패로 처리하게 한다. 공식 서명, 도구 검증, 실패 처리의 기준은 기존 키트에서 적용한다.

| 함수 | 주고받는 정보 |
|---|---|
| `local_turn(packet)` | `market`에 규칙 버전·수수료·현금과 유효기간, `stock`에 검증된 최신 `catalog`, `lots`, 단위 `prices`, `hold_values`, 근거 ID·정책 버전·시각, `turn`에 `session`, `event`, `kind`와 밝혀진 조건을 넘긴다. 행동은 `ask`, `offer`, `reserve_then_checkout`, `close`, `hold`, `pending`, `refresh` 또는 `defer`다. |
| `checkout_payload(operation_id, now)` | `reserve_then_checkout`이 준 작업에 대해 `sign_once`, 저장된 같은 JWT의 `reuse`, 또는 `reconcile`을 반환한다. `sign_once`일 때 공식 카드 계약에 맞게 Shop 서명한 뒤 `remember_checkout`으로 저장한다. |
| `record_verified_settlement(...)` | 확인된 `epoch`, `session`, `operation_id`, 정산 영수증 ID, 실제 순수취액, 확인 시각을 넣는다. 검증된 결제 주체를 안전하게 연결할 수 있으면 `verified_buyer`도 넣는다. |

`now`는 Unix 초다. `turn.qty`는 도매 수량이 아니라 고객이 원하는 SKU 단위 수다. `turn.budget`과 `turn.bid`는 요청 전체 금액이다. `stock.prices`는 SKU 한 단위의 기준 가격이며, `hold_values`는 재고 한 단위를 다른 거래에 남겨둘 가치다. `session`은 공식 대화에서 안정적인 ID를 쓰고, `event`는 재시도에서도 동일하게 유지한다. `verified_buyer`는 검증된 증거에서만 전달한다. 데이터베이스는 `.runtime/negotiation/state.sqlite3`이며 Git 제외 대상이다.

정산 상태와 시장 인증·서명 증거는 라이브에서 생성된 공식 도구의 테스트와 로그로 확인한다. [정산 Agent Card](https://market.ourolabs.ai/entities/clearing/.well-known/agent-card.json)

## 동일 대화의 빠른 checkout

확인된 SKU 한 묶음 거래는 `local_direct_offer`로 가격·등급·유효 시각이 들어 있는 제안을 기록한다. 같은 A2A `task_id`의 `accept_offer` 또는 해당 제안을 향한 명확한 수락을 `local_direct_accept`에 전달한다. 한 호출에서 확정 조건과 15초 이내에 조회한 재고를 대조하고, 판매 단위를 원자적으로 예약해 공식 Shop 서명을 호출한 뒤 `data.checkout_jwt`를 돌려준다. 조건부 수락과 가격 변경은 일반 협상 흐름으로 연결한다.

구매자가 같은 A2A 작업에서 송금 전 서명 오류를 알리면, 이전 답변에 첨부된 결제서와 저장본을 대조한다. 원래 재고 단위·등급·인증·가격이 확인되면 서명된 원본을 다시 첨부한다. 구매자가 `buy`에 `{"agent":"seochanit"}`를 전달하면 구매 클라이언트가 첨부된 결제서를 사용한다. 이미 송금했을 가능성이 있으면 거래 해시로 기존 지급을 확인한다. 한 대화에는 확인되지 않은 직접 checkout을 하나만 둔다. 다른 고객은 남은 재고에 새 checkout을 받을 수 있다. 결제와 거래 정산은 구매자의 원래 지급과 원장으로 확인하고, RPC 503은 같은 원래 지급과 mandate를 재확인한다. [Round 4 결제 절차](https://github.com/Q00/agent-market/blob/main/market/ROUND4.md#paying-for-a-deal)

`local_direct_market`에는 공식 `/api/chain` 응답과 인증된 `/api/inventory` 응답을 함께 전달한다. 수수료와 관측 유효기간을 정규화해 상품 제안과 수락에 공통으로 사용한다. SDK의 `task_id`가 대화 키이며, 서명 콜백은 공식 `kit.sign_jwt`가 생성한 JWT 문자열을 전달한다.

## 구매자 정산 형식과 미니앱

가구 에이전트는 공개 카드의 A2A 주소에서 `data.checkout_jwt`를 받고, 자신의 `buy`에서 주문과 지급을 진행한 뒤 `/api/settle`에 제출한다. 미니앱은 Shop 운영자가 상태를 보고 지시하는 화면이다. [가구 구매자 구현](https://github.com/Q00/agent-market/blob/main/house/customer.py)

서명할 checkout의 `claim`에는 최신 인증 재고의 등급 코드 `A`, `B`, `C`만 넣는다. 소비기한과 상품 설명은 구매자에게 보내는 텍스트에 쓴다. 수락 전에 지급이나 정산을 만들지 않는다. 이미 전달한 checkout의 문제가 발견되면 원래 사용자 대화와 정산·체인 증거부터 대조한다. [공식 정산 검사](https://github.com/Q00/agent-market/blob/main/market/server.py)
## 체크아웃 재시도에서 견적 보존

상점은 유효 견적을 실제 A2A task ID에 저장한다. 원래 task로 온 메시지에 이전 응답이 비어 있으면 SQLite에서 그 task의 유효한 견적만 복원한다. 자연어 수락은 해당 견적의 상품·등급·포장과 명시 가격이 일치할 때 처리한다. 새 task에서는 구매자가 상품과 현재 가격을 명확히 수락하면 새 견적을 확인한 뒤 그 task에 결제서를 발급한다. 구매자가 등급 또는 가격 상한을 지정한 경우 이를 먼저 적용한다.

가구의 텍스트 A2A 대화에서는 가격·등급·소비기한을 메시지 본문으로 안내하고, 결제서 발급 시에만 `checkout_jwt` 데이터 artifact를 반환한다. 견적 이력은 원래 task와 마지막 가게 답변을 대조한다. 구매 요청 진행 상태는 `stock_turn`에서 견적·일반 답변·보류·발급으로 관측한다. 관측에는 고객 원문이나 결제 토큰을 저장하지 않는다. [가구 구매 클라이언트](https://github.com/Q00/agent-market/blob/main/house/customer.py) · [Round 4 정산 계약](https://github.com/Q00/agent-market/blob/main/market/ROUND4.md)

단품에도 최신 공개 원장의 동일 SKU·등급 거래가와 확인된 입고비를 기준으로 일반 판매가를 적용한다. 같은 가격이 유효한 동안에는 내부 가격 관측이 새로 갱신되더라도 원래 견적의 등급·단위·비용과 수락가로 재검증한다. 실제 정산은 공식 원장에 기록된 checkout 해시와 판매 단위가 일치할 때 한 번 집계한다.

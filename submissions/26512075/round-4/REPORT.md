# Round 4 백엔드 설계 보고서 — 재고 한 개에서 정산 한 건까지

> **운영 DB 비공개 안내**
>
> 상점 운영 정책에 따라 재고·협상 DB(`round4`)와 결제 DB(`payment_lab`), 저장된 운영 데이터, 백업본 및 접속 정보는 공개하지 않는다. 이 보고서에는 설계 이해와 검증에 필요한 ERD, 스키마 설명, 테스트 결과를 담았다. 재현 실험에는 별도의 테스트용 DB를 사용한다.

- 학번 26512075 · GitHub 및 시장 이름 `helenjeon101`
- 범위는 현재 작업 폴더의 Python 상점, NestJS, PostgreSQL 두 개와 Kafka다. 아래 수치는 로컬 장애 실험에서 측정했다. 시장 응답은 테스트에서 재현했으며 실제 매출이나 운영 가용률을 나타내지 않는다.

## 핵심 결과

**마지막 재고 한 개를 두 사람이 동시에 사려고 하면 결제서는 한 건만 발급된다. 같은 정산이 네트워크 장애로 여러 번 도착해도 매출에는 한 번만 반영된다.** 첫 번째 문제는 판매할 실물의 식별자 `inventory_unit`으로, 두 번째 문제는 시장 주문 키와 이벤트 식별자 `event_id`로 해결했다.

| 상점에서 생길 수 있는 문제 | 설계 선택 | 검증 결과 |
|---|---|---|
| 문의만 한 손님이 마지막 재고를 점유한다 | 공식 손님의 서명 Receipt 전달과 ACP 세션 생성 시점을 분리했다 | Receipt만 받은 동안 재고가 유지되고, 두 구매자가 마지막 한 개의 발급을 동시에 요청하면 한 건만 성공했다 |
| 결제 DB가 저장한 직후 HTTP 응답이 사라진다 | 상점은 재전송할 주문을 저장하고 Nest는 동일 주문 키를 재사용한다 | 같은 주문을 10회 동시에 재전송해도 같은 이벤트 ID를 반환했다 |
| Kafka가 멈춰 정산까지 중단된다 | 원장과 발행 대기 기록을 함께 커밋하고 별도 워커가 발행한다 | 브로커 연결을 차단한 상태에서 두 DB 조회와 정산 접수가 성공했다 |
| 재시작 후 정산 또는 환불이 중복 집계된다 | 처리 이력과 집계를 같은 트랜잭션에 쓴다 | 정산과 환불이 각각 두 번 전달됐으나 집계 증가는 각각 한 번이었다 |

## 1. 백엔드 전체 구조

[초기 전략 §11](STRATEGY.md)에서 계획한 NestJS와 Kafka의 역할을 정산 기록과 후속 집계로 나누어 구현했다. Python 상점은 손님에게 약속한 조건과 시장에서 확인한 결과를 관리한다. NestJS는 확인된 주문을 결제 원장에 적고, Kafka를 통해 집계에 전달한다.

```mermaid
flowchart TB
    Customer["손님 · 문의와 구매"] --> Shop["Python 상점 · shop_agent.py"]
    Shop <-->|"재고 조회 · 결제 · 원장 대조"| Market["공식 시장"]
    Shop -->|"제안 · 발급 · 정산 확인"| Stock[("round4 · 재고와 협상 · 5433")]
    Stock -->|"전달 대기 주문"| Relay["Python 전달 워커"]
    Relay -->|"POST /payment/market-settlements"| Nest["NestJS · 3000"]
    Nest -->|"확인된 주문과 요청 대조"| Stock
    Nest -->|"거래 · 명세 · 원장 · Outbox 커밋"| Pay[("payment_lab · 결제와 집계 · 5435")]
    Pay -->|"미발행 이벤트"| Pub["Outbox 발행기"]
    Pub -->|"거래별 키"| K["Kafka · payment-events · 9092"]
    K --> Sub["소비자 · payment-aggregates"]
    Sub -->|"처리 이력과 집계 커밋"| Pay
    classDef stock fill:#dcfce7,stroke:#15803d,color:#14532d
    classDef pay fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    classDef bus fill:#fef3c7,stroke:#b45309,color:#78350f
    class Stock stock
    class Pay pay
    class K bus
```

그림의 포트는 로컬 기본값이다. NestJS는 TypeORM으로 [재고 DB(PostgreSQL 17)](backend/compose.yaml)를 읽고, 별도 `pg.Pool`로 [결제 DB(PostgreSQL 16)](backend/compose.payment.yaml)에 쓴다. 발행기와 소비자는 같은 Nest 프로세스에서 동작한다. 선택형 협상 게이트웨이의 Redis가 없어도 이 경로의 재고 예약, 원장, 중복 처리 이력은 PostgreSQL에 남는다.

| 저장소 | 답할 수 있는 질문 | 설계 근거 |
|---|---|---|
| `round4` | 어떤 상품을 얼마에 제안했고, 어느 실물을 예약했으며, 시장이 어떤 주문을 정산했는가? | [상점 스키마](backend/db/schema.sql) · [재고 동기화](backend/src/negotiation/market_inventory.py) |
| `payment_lab` | 주문에 대응하는 거래는 무엇이며, 각 계정의 증감액과 발행·집계 상태는 무엇인가? | [마이그레이션 적용 순서](backend/apply-payment-migrations.sh) · [결제 원장 서비스](backend/round_noruback/src/payment/ledger/payment-ledger.service.ts) |

### 1.1 상점 에이전트 구조 — 문의에서 구매 승인까지

전체 구조도의 **Python 상점**을 확대하면 손님과 운영자가 서로 다른 입구로 들어온다. 손님은 A2A 메시지로 상품을 묻고 구매 의사를 전달한다. 운영자는 미니앱에서 판매 현황을 확인하거나 입고 견적과 포럼 게시를 요청한다. 두 경로는 같은 모델과 도구를 사용하되 요청마다 실행할 수 있는 작업이 다르다.

```mermaid
flowchart TB
    C["손님 · A2A SendMessage"] --> S["shop_agent.py · 요청 분류"]
    O["운영자 · 미니앱"] --> A["miniapp.py · 요청과 권한 확인"]
    S -->|"일반 문의"| Q["TalkPriceHandler · 재고와 가격 조회"]
    S -->|"제안·흥정·구매 확정"| G["현재 제안과 구매 조건 대조"]
    A -->|"판매 현황"| D["확인된 정산과 재고로 응답"]
    Q -->|"조건이 명확함"| F["수량·기한·가격 직접 응답"]
    Q -->|"맥락 해석 필요"| M
    A -->|"견적·게시 요청"| M
    G -->|"새 구매 확정 검토"| M
    subgraph Mind["모델 판단과 도구 실행"]
        M["ShopMind · 대화와 대기 메시지 관리"]
        M <-->|"상황 전달 · 다음 행동 선택"| L["ShopModel · 모델 호출"]
        M <-->|"도구 호출 · 결과 확인"| T["Toolbox · Forge 도구"]
    end
    M -->|"reply · 메시지 ID 지정"| R["문의 답변 또는 승인 보류"]
    M -->|"구매 검토에 명시적 승인"| V["CheckoutService · 제안과 실물 재검증"]
    V -->|"검증 통과"| H["상점 전용 서명 권한"]
    H --> B["Receipt 또는 경로별 결제서 발급"]
    classDef read fill:#dcfce7,stroke:#15803d,color:#14532d
    classDef model fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    classDef issue fill:#fef3c7,stroke:#b45309,color:#78350f
    class Q,D,F read
    class M,L,T model
    class G,V,H,B issue
```

**한 메시지에 질문이 두 개라면 어떻게 답할까?** [복합 문의 테스트](backend/round_noruback/test/recovery/negotiation-grant.test.py)에서 손님은 승합차 소모품이 있는지 묻고 세탁망 C등급 1개의 가격도 재확인했다. 상점은 테스트 재고에서 세탁망 가격 4,563크레딧을 확인한 뒤, 앞선 대화와 참고가를 붙여 나머지 질문만 모델에 전달했다. 두 답변을 합쳐 손님에게 한 번에 보냈고 결제서는 발급하지 않았다. 이 방식은 모델이 이미 확인한 가격을 다시 추정할 여지를 줄인다.

| 구성 요소 | 실제 동작 | 설계상 장점 |
|---|---|---|
| [상점 진입점](shop_agent.py) · [가격 문의](backend/src/negotiation/talk_prices.py) | 일반 문의, 공식 손님의 제안·확정, 서명된 구매자 요청, ACP 세션을 구분한다 | 수량이나 가격이 명확한 문의는 모델 응답을 기다리지 않고 처리할 수 있다 |
| [ShopMind·ShopModel](model_limits.py) · [Agent Kit](scripts/round4/agent_kit.py) | [상점 목표와 역할](agent.json), 메모, 도구 목록을 바탕으로 현재 메시지와 최근 대화부터 읽는다. `reply.to`로 대기 중인 메시지 ID를 지정한다 | 대화가 길어져도 현재 요청을 우선하고, 동시 문의에서 답변 대상을 구분한다 |
| [Forge 실행기](scripts/round4/forge_runner.py) · [도구 모음](tools/) | 모델은 `forge_tool`로 도구를 만들거나 갱신한다. 테스트를 통과한 도구를 등록하고 재시작 때 `forge.json`의 해시와 권한·구현·테스트 파일을 대조한다 | [시장 조회](tools/market_read/logic.py), [가격 검산](tools/pricing_check/logic.py), [대안 추천](tools/alternative_select/logic.py)을 독립적으로 개선하고 재사용할 수 있다 |
| [미니앱](scripts/round4/miniapp.py) · [포럼 게시 관리](scripts/round4/forum_draft.py) | 운영자의 게시 요청은 해당 메시지에 부여한 권한을 확인한다. 자율 홍보는 대기 중인 요청이 없는 별도 실행에서 재고와 중복을 확인한다 | 손님의 조회 요청이 포럼 게시 권한으로 쓰이지 않는다 |
| [구매 의사 확인](backend/src/negotiation/forum_purchase.py) · [발급 서비스](backend/src/negotiation/checkout_service.py) | 새 구매 확정은 모델이 `data.intent=confirm`으로 승인해야 한다. 발급 서비스가 현재 조건을 검증하고 `ShopSigner`는 상점 결제서 서명 권한을 제한한다 | 모델 응답 지연이나 승인 보류 시 발급을 멈춘다. 일반 대화와 Forge 도구에는 상점 결제서 서명 권한을 주지 않는다 |

공식 손님은 먼저 서명된 Receipt를 받고, 실제 구매를 실행할 때 ACP 세션에서 JWT를 받는다(§2.2). 지갑으로 서명한 구매자의 직접 요청은 [SendMessage](backend/src/negotiation/send-message.ts)와 [협상 어댑터](backend/src/negotiation/adapter.ts)를 거쳐 [발급 서비스 연결 코드](backend/src/negotiation/grant-ports.mts)로 같은 `CheckoutService`를 호출한다. 손님 응대와 별도로 [백그라운드 워커](backend/src/negotiation/checkout_maintenance.py)가 재고 동기화, 만료 예약 정리, 시장 원장 대조와 Nest 전달을 맡는다.

## 2. 재고 DB — 제안할 수 있는 상품과 판매할 수 있는 실물

### 2.1 상품을 찾는 키와 한 개를 예약하는 키

같은 SKU로 입고한 두 상품도 등급, 원가, 남은 기한이 다를 수 있다. 예를 들어 표백제 `G2d703bf8` 두 개 중 한 개에 이미 JWT를 발급했다면 시장 목록에 두 개가 남아 있어도 새 손님에게 제안할 수 있는 수량은 최대 한 개다. 이 예시는 수량 산정 방식을 설명하기 위한 가정이다.

```mermaid
erDiagram
    inventory ||--o{ market_inventory_units : "SKU별 보유 실물"
    inventory ||--o{ negotiation_grant : "SKU별 제안"
    negotiation_grant ||--o{ negotiation_bids : "흥정 이력"
    negotiation_grant ||--o| negotiation_checkout : "거래별 최대 한 번 발급"
    negotiation_checkout ||--o| confirmed_market_settlements : "시장 원장 대조"
    inventory {
        text sku PK
        int market_stock
        int stock
        bigint unit_cost
        bigint ask_unit_price
    }
    market_inventory_units {
        text unit PK
        text sku FK
        text grade
        bigint cost
        float expires_at
    }
    negotiation_grant {
        text trade_id PK
        text sku FK
        text inventory_unit
        text offer_version
        bigint unit_price
        jsonb customer_receipt
    }
    negotiation_bids {
        text trade_id PK, FK
        text message_id PK
        text source_version
        bigint amount
    }
    negotiation_checkout {
        text trade_id PK, FK
        text inventory_unit UK
        text message_id
        text route
        jsonb acp_session
    }
    confirmed_market_settlements {
        text market PK
        bigint chain PK
        text order_id PK
        text trade_id FK, UK
        text checkout_hash
        bigint ledger_seq
        timestamptz delivered_at
    }
```

두 ERD는 주요 컬럼과 실제 외래 키 관계를 발췌했다. PK는 기본 키, FK는 외래 키, UK는 고유 키다. 한 테이블에서 여러 컬럼에 PK가 있으면 이들을 합친 복합 키다.

- **시장 재고와 판매 가능 수량을 구분한다.** `market_stock`은 동기화 때 확인한 보유 수량이다. `available_market_units` 뷰는 A·B·C 등급만 남기고 기한이 지난 실물, 발급된 실물, 유효한 예약분을 제외한다. 동기화는 이 결과로 `stock`을 갱신한다. 시간이 지나 기한이 만료될 수 있어 문의 시점에도 뷰를 읽는다.
- **동기화 뒤에도 예약이 유지된다.** 시장 실물 목록은 교체할 수 있도록 별도 테이블에 둔다. 제안과 발급 기록에는 당시의 실물 ID를 보존한다. 동기화와 발급은 같은 SKU 행을 잠그고, 발급 테이블의 `UNIQUE(inventory_unit)`가 같은 실물에 대한 두 번째 발급을 막는다.
- **시장이 느릴 때도 문의에 답할 수 있다.** 재고 문의는 먼저 시장 동기화를 시도하고 실패하면 `market_inventory_sync.checked_at`과 로컬 목록을 읽는다. 발급 직전에는 시장 실물과 제안 조건을 다시 확인한다. 오래된 조회 결과만으로 발급하지 않는다.

### 2.2 공식 손님의 Receipt와 결제서 발급

```mermaid
sequenceDiagram
    participant C as 손님
    participant S as Python 상점
    participant R as round4
    participant M as 공식 시장
    C->>S: 현재 제안에 구매 의사 전달
    S->>R: 제안 버전·가격·기한 확인 후 모델 승인 결과 반영
    S-->>C: 상점 서명 Receipt
    alt 구매를 진행하지 않음
        Note over S,R: Receipt만으로는 재고 차감 없음
    else buy 실행
        C->>S: Receipt로 ACP 세션 요청
        S->>M: 해당 실물의 판매 조건 재확인
        M-->>S: SKU·unit·등급·원가·기한
        alt 제안과 재고가 유효함
            S->>R: 재고 예약·JWT 및 세션 기록을 함께 커밋
            S-->>C: 서명된 결제서가 포함된 세션
            C->>S: 구매자 결제 승인 전달
            S->>M: 시장 정산 요청
            S->>M: 공개 원장 조회
            S->>R: 일치하는 정산과 읽은 위치를 함께 저장
        else 만료 또는 다른 구매자가 선점
            S-->>C: 발급 중단
        end
    end
```

공식 손님의 `talk()` 경로에서는 [Receipt 발급](backend/src/negotiation/checkout_service.py)과 [ACP 세션 생성](backend/src/negotiation/acp_shop.py)을 나눴다. 손님이 구매를 미뤄도 다른 손님에게 판매할 수 있다. 반대로 Receipt를 받은 뒤 품절될 수 있으므로 세션을 만들 때 재검증한다.

발급 전 만료된 예약은 [정리 워커](backend/src/negotiation/checkout_maintenance.py)가 해제한다. 이미 전달한 JWT는 상점에서 취소하거나 만료 처리해도 시장에서 결제가 이뤄질 수 있다. 이 때문에 발급된 실물을 자동으로 재판매하지 않는다. 제안별 마지막 단계는 `forum_offer_status` 뷰에서 확인할 수 있다.

## 3. 결제 DB — 판매 당시 상품과 금액을 함께 보존하기

### 3.1 두 DB에서 같은 주문을 찾는 방법

상점은 시장 원장의 정산 기록을 직접 결제 또는 ACP 세션에 사용한 JWT의 해시, 상품, 실물, 가격과 대조한다. 확인한 주문은 `confirmed_market_settlements`에 저장하고 원장을 어디까지 읽었는지 `checkout_ledger_cursor`에 남긴다. 두 기록은 한 트랜잭션에 저장하므로 커밋 전 중단되면 같은 페이지부터 다시 확인할 수 있다.

| 식별자 | 역할 | 중복 또는 오류를 막는 위치 |
|---|---|---|
| `trade_id` | 상점에서 제안과 발급 기록을 연결 | `negotiation_checkout`의 기본 키 |
| `(market, chain, order_id)` | 양쪽 DB가 공유하는 시장 주문 키 | `confirmed_market_settlements`와 `payment_market_orders`의 복합 기본 키 |
| `txn_id` | 결제 DB에서 거래·명세·원장·이벤트를 연결 | 시장 주문 키 배열을 JSON으로 직렬화해 SHA-256 해시를 만들고 `market:` 접두어를 붙인다 |
| `event_id` | 한 거래의 정산 이벤트와 환불 이벤트를 각각 식별 | 같은 소비자 그룹에서 `(consumer_name, event_id)`를 한 번만 기록 |

[상점 전달 워커](backend/src/negotiation/checkout_maintenance.py)가 확인한 주문을 보내면 [Nest 정산 API](backend/round_noruback/src/payment/market-settlements.controller.ts)가 `round4`에서 같은 주문을 다시 읽어 요청과 대조한다. 금액, 수수료, 결제서 해시, SKU, 실물 ID 등이 달라지면 HTTP 409로 거부한다. 일시 장애는 재시도하고 409는 `delivery_conflict`로 분리한다.

**각 DB 안에서는 외래 키로 연결하고, 두 DB 사이는 시장 주문 키와 검증된 상품 명세로 연결한다.** `payment_trade_items.sku`에서 `round4.inventory.sku`로 직접 연결되는 외래 키는 없다. 판매 당시의 SKU와 실물 ID를 복사해 두므로 현재 재고 목록에서 상품이 사라져도 과거 거래를 조회할 수 있다.

### 3.2 결제 원장과 발행 대기열

```mermaid
erDiagram
    payment_trades ||--o| payment_trade_items : "거래 상품"
    payment_trade_items ||--o| payment_market_orders : "시장 주문"
    payment_trades ||--o{ ledger_entries : "계정별 증감"
    payment_trades ||--o{ transaction_events : "정산과 환불"
    transaction_events ||--o| outbox_events : "발행 상태"
    outbox_events ||--o{ payment_outbox_attempts : "시도 이력"
    outbox_events ||--o| payment_outbox_holds : "운영 보류"
    payment_trades {
        text txn_id PK
        text contract_hash
        bigint amount
        bigint fee
        text status
    }
    payment_trade_items {
        text txn_id PK, FK
        text sku
        text inventory_unit
        int quantity
    }
    payment_market_orders {
        text market PK
        bigint chain PK
        text order_id PK
        text txn_id FK, UK
    }
    ledger_entries {
        bigint id PK
        text txn_id FK
        text phase
        text account
        bigint delta
    }
    transaction_events {
        uuid event_id PK
        text txn_id FK
        text event_type
        jsonb payload
    }
    outbox_events {
        uuid event_id PK, FK
        int attempts
        timestamptz next_attempt_at
        timestamptz published_at
    }
    payment_outbox_attempts {
        uuid event_id PK, FK
        int attempt_no PK
        text stage PK
    }
    payment_outbox_holds {
        uuid event_id PK, FK
    }
```

[시장 정산 저장 함수](backend/round_noruback/src/payment/ledger/payment-ledger.service.ts)는 거래, 상품 명세, 주문 매핑, 원장, 이벤트와 Outbox를 **같은 결제 DB 트랜잭션**에서 저장한다. 하나라도 실패하면 모두 롤백한다. 상품 명세는 현재 한 거래에 실물 한 개만 지원한다. 모의 결제에는 상품 명세가 없을 수도 있다.

### 3.3 금액 검산 — 5,000크레딧 거래 한 건

[통합 테스트의 주문](backend/round_noruback/test/recovery/market-settlement.test.py)은 판매가 5,000, 구매자 수수료 260, 상점 수수료 260크레딧이다. 시장 주문은 확인한 수수료를 사용한다. 모의 결제의 3% 수수료 규칙은 이 예시에 적용하지 않는다.

| 단계 | 구매자 `user` | 판매자 `seller` | 플랫폼 `platform` | 합계 |
|---|---:|---:|---:|---:|
| 정산 | −5,260 | +4,740 | +520 | **0** |
| 전액 환불 | +5,260 | −4,740 | −520 | **0** |
| 두 단계 누계 | **0** | **0** | **0** | **0** |

**구매자가 낸 금액, 판매자가 받은 금액, 수수료를 각각 검산할 수 있다.** [원장 제약과 트리거](backend/migrations/013_payment_ledger.sql)는 같은 거래·단계·계정의 중복 행과 기존 원장·이벤트의 수정 및 삭제를 막는다. 환불은 정산 당시 세 행의 부호를 바꿔 새로 기록한다. 이후 가격이나 수수료 정책이 바뀌어도 기존 정산을 기준으로 잔액을 복원할 수 있다.

## 4. 장애 복구 — 어디에서 다시 시작하는가

정산이 끝난 뒤에도 두 곳에서 응답이 사라질 수 있다. 첫 번째는 Nest가 주문을 저장한 뒤 Python 상점에 응답할 때다. 두 번째는 Kafka가 이벤트를 받았지만 발행기가 DB에 완료 표시를 남기기 전이다. 각 단계에 대기 기록과 중복을 판별할 키를 두었다.

```mermaid
flowchart TD
    A["payment_lab · 원장과 Outbox 커밋"] --> P["미발행 이벤트 선택"]
    P --> K{"Kafka에 도착했는가"}
    K -->|"미도착"| R["같은 event_id로 재시도"]
    R --> P
    K -->|"도착"| B{"ACK 후 발행 시각 기록"}
    B -->|"기록 전 중단"| R
    B -->|"성공"| H["Outbox 발행 완료"]
    K -->|"도착"| I{"소비자 검증"}
    I -->|"형식 오류·원본 불일치"| J["격리 기록 저장"]
    I -->|"유효"| L{"그룹 내 최초 처리인가"}
    L -->|"최초"| T["처리 이력과 집계 동시 커밋"]
    L -->|"중복"| M["집계 유지"]
    J --> N["Kafka 오프셋 확정"]
    T --> N
    M --> N
    classDef stored fill:#dcfce7,stroke:#15803d,color:#14532d
    classDef wait fill:#fef3c7,stroke:#b45309,color:#78350f
    class H,T,N stored
    class R,J wait
```

그림은 두 번째 장애 지점을 보여준다. 발행 완료 표시와 소비자 처리는 독립적으로 진행된다. Kafka가 메시지를 받았다면 발행기의 완료 표시가 늦어져도 소비할 수 있다. 이때 재발행을 허용하면서 **소비자 그룹별로 같은 이벤트가 집계에 주는 효과를 한 번으로 제한**한다.

| 장애 지점 | 복구 방법 | 보호하는 결과 |
|---|---|---|
| 시장 정산 후 Nest 연결 실패 | `delivered_at`이 비어 있고 충돌이 없는 주문을 5초부터 최대 320초 간격으로 재전송한다 | 상점 프로세스를 재시작해도 확인한 주문이 남는다 |
| Kafka 초기 연결 실패 또는 실행 중 단절 | Nest API는 정산을 접수한다. 워커가 두 클라이언트를 정리하고 1·2·4·8·16·30초 간격으로 다시 연결한다 | 브로커 장애와 DB 접수 장애를 구분한다 |
| 거래 A의 발행 지연 | ACK를 최대 10초 기다리고 실패한 이벤트는 5초부터 최대 5분까지 다시 시도한다. 같은 거래의 환불은 정산 발행 완료 뒤에 선택한다 | A의 재시도 대기 중 B의 정산을 진행한다 |
| 집계 DB의 일시 장애 | 트랜잭션을 롤백하고 오프셋을 확정하지 않는다 | 처리되지 않은 메시지를 다시 읽는다 |
| 잘못된 메시지 | 원본 바이트, 토픽·파티션·오프셋, 실패 이유를 `payment_quarantine`에 저장한 뒤 다음 메시지로 이동한다 | 오류 증거를 보존하면서 뒤의 정상 주문을 집계한다 |

소비자는 저장된 이벤트 원본과 HMAC을 확인한다. 정산보다 먼저 도착한 환불은 원 정산의 처리 여부를 최대 5회 확인한 뒤 격리한다. 원본 자체의 HMAC 검증 실패나 격리 기록 저장 실패는 오프셋을 넘기지 않는다. 격리된 메시지는 내부 함수 `replayQuarantined()`로 다시 검증할 수 있다.

구현 근거는 [발행 대상 선택과 ACK 처리](backend/round_noruback/src/outbox/outbox-publisher.ts), [워커 생명주기](backend/round_noruback/src/payment/payment-kafka.worker.ts), [오프셋 확정과 격리](backend/round_noruback/src/payment/payment-delivery.ts), [소비자 중복 검사와 집계](backend/round_noruback/src/payment/consumers/payment-event.consumer.ts)에 있다.

## 5. 검증 결과와 남은 과제

### 5.1 로컬 장애 실험

테스트는 일회용 PostgreSQL과 테스트용 Kafka 토픽을 사용했다. 시장 응답을 모의로 구성하고 실제 저장·발행·소비 코드를 실행했다. 워커 장애 실험에서는 테스트 프로세스의 Kafka 연결만 차단하고 관리용 연결은 유지해 오프셋을 관찰했다.

| 실험과 근거 | 관측 결과 |
|---|---|
| [공식 손님과 재고 동기화](backend/round_noruback/test/recovery/negotiation-grant.test.py) | Receipt 만료·취소·제안 변경 뒤 ACP 세션 생성은 409로 거부됐고 판매 가능 수량은 유지됐다. 시장 조회 실패 시 로컬 재고 조회와 발급 후 동기화도 검증했다 |
| [마지막 재고와 제안 버전](backend/round_noruback/test/recovery/market-settlement.test.py) | 마지막 실물에 구매자 2명이 동시에 발급을 요청해 1건이 성공했다. 만료 처리 후에도 발급된 실물의 판매 가능 수량은 0이었다. 흥정으로 버전이 바뀐 뒤 이전 제안은 발급에 실패했다 |
| [시장 정산 전달](backend/round_noruback/test/recovery/market-settlement.test.mjs) | 동일 주문 10회 재전송은 같은 이벤트 ID로 응답했다. 금액·해시·수수료를 변경하면 각각 409를 반환했다. 잘못된 메시지 3건을 격리하고 정상 정산 2건, 금액 10,000, 수수료 1,040을 집계했다 |
| [정산·환불 동시 요청과 ACK 직후 중단](backend/round_noruback/test/recovery/payment-recovery.test.mjs) | 정산 20건과 환불 20건을 단계별로 동시에 실행했다. 단계별 요청 20건이 모두 같은 단계의 이벤트 ID를 반환했다. 커밋 직전 실패는 롤백됐고, 재발행을 포함한 Kafka 전달 4건이 집계 2건으로 반영됐다 |
| [워커 기동·단절·종료](backend/round_noruback/test/recovery/payment-worker.test.mjs) | 초기 연결 실패 중 DB 두 곳은 HTTP 200, Kafka는 503이었다. 실행 도중 단절 후 같은 이벤트 ID로 집계가 복구됐다. 소비자 그룹 멤버는 복구 후 1명, 앱 종료 후 0명이었다 |
| [로컬 큐와 Kafka 비교](backend/round_noruback/test/recovery/broker-comparison.test.mjs) | 12월 15일 각 3회 실행했다. 장애 주입부터 A의 환불 집계 커밋까지 중앙값은 로컬 FIFO 5,800ms, Kafka 5,817ms였다. 두 경로 모두 B 정산 → A 정산 → A 환불 순서로 커밋했다 |

마지막 실험에서 중앙값 차이는 17ms였다. 두 경로가 같은 Outbox 재시도 대기를 사용하고 표본이 작기 때문에 이 차이로 처리량 우열을 판단하기 어렵다. 중요한 결과는 **거래 A의 정산이 늦어져도 B가 진행되고, A의 환불이 자기 정산을 앞서지 않았다는 점**이다.

### 5.2  현재 한계와 다음 검증

1. **DB 간 반영에는 시차가 있다.** 각 DB가 따로 커밋하므로 시장 확인 직후에는 결제 DB 집계가 뒤따라올 수 있다. 가장 오래 대기한 주문의 경과 시간과 충돌·격리 건수를 함께 측정해야 운영 지연을 판단할 수 있다.
2. **동시 재고 문의는 직렬화될 수 있다.** 현재 동기화는 시장 응답을 기다리는 동안 PostgreSQL 잠금을 유지한다. 다음 검증 목표는 동시 문의 20건이 동일한 시장 조회 1회를 공유하고 결제서 발급 직전에는 별도로 실물을 재확인하는 것이다.
3. **거래당 실물 한 개와 단일 로컬 브로커로 검증했다.** 여러 실물의 부분 환불, 브로커 노드 장애 시 복제 전환, 외부 시장에서의 장기 가용성은 이번 실험 범위에 포함하지 않았다.

## 부록. 재현 경로

[백엔드 실행 안내](backend/round_noruback/README.md)에 따라 Node.js, Python 의존성, Docker와 테스트용 Kafka 브로커를 준비한다. 아래 명령은 `round-4/backend/round_noruback/`에서 실행한다. Python 실행 파일은 필요하면 `R4_PYTHON`으로 지정한다.

```sh
npm ci
npm run build
npm run lint
npm test
npm run test:negotiation
npm run test:settlement
npm run test:worker
npm run test:recovery
npm run test:brokers
```

공식 손님 앱을 직접 불러오는 협상 테스트는 `R4_CUSTOMER_PY`에 호환되는 `customer.py` 경로가 필요하다. 기존 DB에 스키마를 반영하는 [prepare-databases.sh](backend/prepare-databases.sh)는 테스트와 별도로 실행한다. 재고 DB에는 [schema.sql](backend/db/schema.sql)을 적용하고, 결제 DB에는 [013~019 적용 목록](backend/apply-payment-migrations.sh)을 사용한다. 이 보고서는 작업 폴더를 기준으로 작성했다. 새 clone에서 재현하려면 미추적 상태인 마이그레이션, 적용 스크립트, 신규 워커 상태 조회 코드와 정산 테스트도 제출본에 포함해야 한다.

<p align="center">
  <a href="http://nestjs.com/" target="blank"><img src="https://nestjs.com/img/logo-small.svg" width="120" alt="Nest Logo" /></a>
</p>

[circleci-image]: https://img.shields.io/circleci/build/github/nestjs/nest/master?token=abc123def456
[circleci-url]: https://circleci.com/gh/nestjs/nest

  <p align="center">A progressive <a href="http://nodejs.org" target="_blank">Node.js</a> framework for building efficient and scalable server-side applications.</p>
    <p align="center">
<a href="https://www.npmjs.com/~nestjscore" target="_blank"><img src="https://img.shields.io/npm/v/@nestjs/core.svg" alt="NPM Version" /></a>
<a href="https://www.npmjs.com/~nestjscore" target="_blank"><img src="https://img.shields.io/npm/l/@nestjs/core.svg" alt="Package License" /></a>
<a href="https://www.npmjs.com/~nestjscore" target="_blank"><img src="https://img.shields.io/npm/dm/@nestjs/common.svg" alt="NPM Downloads" /></a>
<a href="https://circleci.com/gh/nestjs/nest" target="_blank"><img src="https://img.shields.io/circleci/build/github/nestjs/nest/master" alt="CircleCI" /></a>
<a href="https://discord.gg/G7Qnnhy" target="_blank"><img src="https://img.shields.io/badge/discord-online-brightgreen.svg" alt="Discord"/></a>
<a href="https://opencollective.com/nest#backer" target="_blank"><img src="https://opencollective.com/nest/backers/badge.svg" alt="Backers on Open Collective" /></a>
<a href="https://opencollective.com/nest#sponsor" target="_blank"><img src="https://opencollective.com/nest/sponsors/badge.svg" alt="Sponsors on Open Collective" /></a>
  <a href="https://paypal.me/kamilmysliwiec" target="_blank"><img src="https://img.shields.io/badge/Donate-PayPal-ff3f59.svg" alt="Donate us"/></a>
    <a href="https://opencollective.com/nest#sponsor"  target="_blank"><img src="https://img.shields.io/badge/Support%20us-Open%20Collective-41B883.svg" alt="Support us"></a>
  <a href="https://twitter.com/nestframework" target="_blank"><img src="https://img.shields.io/twitter/follow/nestframework.svg?style=social&label=Follow" alt="Follow us on Twitter"></a>
</p>
  <!--[![Backers on Open Collective](https://opencollective.com/nest/backers/badge.svg)](https://opencollective.com/nest#backer)
  [![Sponsors on Open Collective](https://opencollective.com/nest/sponsors/badge.svg)](https://opencollective.com/nest#sponsor)-->

## 로컬 DB와 실행 환경

아래 명령은 모두 `backend/round_noruback/`에서 실행합니다. 검증 환경은 Node.js 24, npm, Docker Compose v2입니다.

| 호스트 접속 주소 | 역할 | Nest 연결 방식 |
| --- | --- | --- |
| `127.0.0.1:5433/round4` | 재고와 협상 권한 | TypeORM, 기본 사용자 `round4` |
| `127.0.0.1:5435/payment_lab` | 결제 원장, Outbox, 소비자 중복 처리 기록과 집계 | PostgreSQL 풀, 기본 사용자 `payment_dev` |

두 PostgreSQL 컨테이너의 내부 포트는 모두 5432입니다. 마이그레이션은 해당 DB 연결을 사용합니다.

| 설정 파일 | 변수 | 용도 |
| --- | --- | --- |
| `../.env` | `DB_PASSWORD` | 재고 DB 생성과 Nest 접속에 필요 |
| `../.env` | `DB_HOST`, `DB_PORT`, `DB_USERNAME`, `DB_DATABASE` | 재고 접속 기본값은 각각 `127.0.0.1`, `5433`, `round4`, `round4` |
| `../.env.payment` | `PAYMENT_DB_PASSWORD`, `PAYMENT_DATABASE_URL` | Compose가 사용하는 비밀번호와 Nest 접속 URI. URI 형식은 `postgresql://payment_dev:<URL 인코딩한 비밀번호>@127.0.0.1:5435/payment_lab` |
| `../.env.payment` | `EVENT_HMAC_SECRET` | 정산·환불 이벤트 서명과 소비자 검증에 쓰는 공통 비밀값 |
| `../.env.payment` | `PAYMENT_SIMULATION_KEYS` | 서명된 계약 시뮬레이션에 쓰는 당사자 이름과 서명 키의 JSON 객체 |
| `../.env` 또는 실행 환경 | `KAFKA_BROKERS` | 지정하면 Nest 워커가 실행됩니다. 쉼표로 브로커 주소를 구분합니다. 로컬 기본 브로커 주소는 `127.0.0.1:9092`입니다. |
| `../.env` 또는 실행 환경 | `KAFKA_PORT`, `PAYMENT_KAFKA_TOPIC`, `PAYMENT_KAFKA_GROUP` | Compose의 호스트 포트(기본 `9092`), 워커 토픽(기본 `payment-events`), 소비자 그룹(기본 `payment-aggregates`) |
| 실행 환경 | `PORT` | Nest HTTP 포트. 기본값은 `3000` |

Nest는 앱 디렉터리의 `.env`, `../.env`, `../.env.payment` 순서로 설정을 읽습니다. 중복 이름은 앞 파일이 우선하며, 실행 환경에 지정한 값이 최우선입니다. 비밀값과 SQL은 Git 제출에서 제외하므로 새 clone에는 두 환경 파일, 재고 원본 `../db/schema.sql`, 결제 원본 SQL을 `../migrations/`에 별도로 준비해야 합니다.

## DB 준비와 앱 실행

```sh
npm ci
sh ../prepare-databases.sh
npm run build
npm start
```

준비 스크립트는 두 DB가 준비된 뒤 재고 스키마와 결제 마이그레이션을 적용합니다. 결제 SQL의 실행 순서는 `../apply-payment-migrations.sh` 한 곳에서 관리합니다. 새 결제 SQL을 추가할 때 그 목록에 파일명을 추가하세요. 빈 결제 볼륨의 Compose 초기화, 기존 볼륨의 준비 스크립트, 일회용 복구·워커 테스트가 모두 같은 목록을 실행합니다. 이미 적용한 결제 버전은 SQL에서 건너뜁니다.

## Kafka 워커와 Outbox 관측

워커를 함께 실행하려면 기본 포트·토픽 기준으로 다음 명령을 사용합니다.

```sh
docker compose --env-file ../.env -f ../compose.yaml --profile kafka up -d --wait kafka
docker compose --env-file ../.env -f ../compose.yaml exec -T kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:29092 --create --if-not-exists --topic payment-events --partitions 1 --replication-factor 1
KAFKA_BROKERS=127.0.0.1:9092 npm start
```

로컬 상시 실행 환경은 `../.env`에 `KAFKA_BROKERS=127.0.0.1:9092`, `NEST_BIND_ADDRESS=127.0.0.1`을 둡니다. 현재 호스트에서는 `round4-nest` tmux 세션에서 빌드된 앱을 실행합니다. 호스트 재시작 후에는 두 PostgreSQL과 Kafka·Redis를 기동하고, 마이그레이션 적용 후 이 디렉터리에서 `npm run build`와 `tmux new-session -d -s round4-nest -c "$PWD" 'exec node dist/main.js'`를 실행합니다. 소비자 그룹은 워커가 브로커에 가입할 때 생성됩니다.

`017_payment_outbox_holds.sql`은 보류할 이벤트 ID를 보관하는 빈 테이블을 만듭니다. 특정 이벤트를 보존하려면 워커를 켜기 전에 해당 ID를 `public.payment_outbox_holds`에 등록합니다. 발행기는 보류한 이벤트의 시도 횟수와 재시도 시각을 유지하고 다른 거래를 처리합니다. 보류한 정산에 대응하는 환불도 정산 발행까지 대기합니다.

`GET /database`와 `GET /payment`는 각각 재고 테이블과 결제 원장 테이블을 조회할 수 있으면 200, 조회할 수 없으면 503을 반환합니다. 결제 DB 응답의 `mode`는 `simulation`입니다. `/cache`와 `/contracts`에는 공개 CRUD가 없습니다. 별도 Python 협상 게이트웨이를 실행할 때는 프로세스 환경에 `R4_REDIS_URL` 또는 `REDIS_URL`을 전달하세요. 둘 다 지정하면 `R4_REDIS_URL`이 우선합니다. 로컬 Redis는 `docker compose -f ../compose.yaml up -d --wait redis`로 시작합니다.

로컬 모의 계약은 `PAYMENT_SIMULATION_KEYS`에 지정한 당사자 이름과 키를 사용합니다. Nest Observe 전송은 `OBSERVE_APP_KEY`와 `OBSERVE_APP_SECRET`이 모두 설정된 환경에서 활성화합니다.

발행기는 ACK를 최대 10초 기다립니다. 실패한 이벤트는 5초 후 다시 시도하며 연속 실패 시 대기 시간을 두 배씩 늘립니다(최대 5분). 그동안 다른 거래를 발행할 수 있고, 같은 거래의 환불은 정산 ACK가 DB에 기록된 뒤 발행합니다. 타임아웃 후 같은 이벤트가 다시 전달될 수 있습니다. 소비자는 같은 그룹에서 `event_id`별로 집계를 한 번만 반영하고 DB 커밋 후 Kafka 오프셋을 확정합니다.

`GET /outbox`는 최근 100건, `GET /outbox/:id`는 이벤트 UUID 한 건을 조회합니다. `attempts`는 발행 시도 횟수이고 `next_attempt_at`은 미발행 이벤트의 다음 시도 가능 시각입니다. 현재 시도가 실패했으면 `error_code`로 ACK 대기 만료(`broker_publish_timeout`)와 브로커 오류(`broker_publish_failed`)를 구분합니다. 발행이 끝나면 `published_at`이 채워지고 `next_attempt_at`은 `null`입니다.

## 테스트

| 명령 | 실행 조건과 확인 항목 |
| --- | --- |
| `npm run lint`, `npm test` | 정적 검사와 단위 테스트 |
| `npm run test:e2e` | DB 준비 후 실행. 두 로컬 DB를 사용해 HTTP 조회와 결제 흐름 검증 |
| `npm run test:recovery` | Docker가 일회용 PostgreSQL과 Kafka를 시작. 정산·환불 동시 요청, 커밋 직전 실패, ACK 직후 종료, 거래 간 재시도 격리 검증 |
| `npm run test:worker` | 위 Kafka 브로커를 실행한 뒤 사용. 일회용 DB와 전용 토픽·그룹에서 자동 발행 및 DB 커밋 후 오프셋 확정 검증. 다른 브로커를 쓰면 명령 실행 환경에 `KAFKA_BROKERS` 지정 |

### 협상 결제서와 재고

`npm run test:negotiation`은 Docker의 일회용 재고·결제 DB와 Round 4 키트의 임시 서명기를 사용합니다. `R4_PYTHON`으로 Round 4 키트 의존성과 `psycopg[binary,pool]`이 설치된 Python을 지정할 수 있습니다. 로컬 DB 스키마 준비는 `sh ../prepare-databases.sh`를 사용합니다.

공식 손님 앱의 결제서 캐시도 검증하려면 `R4_CUSTOMER_PY=/path/to/house/customer.py npm run test:negotiation`을 실행합니다. 테스트는 고정 버전의 파일 해시를 확인한 뒤 상점의 실제 응답을 손님의 `Visit.talk()`에 전달하고, 취소·상품 변경 후 `Visit.buy()`가 이전 결제서를 사용하지 않는지 검사합니다. 같은 실행에서 공식 손님 앱의 구매 확정과 Receipt 기반 ACP 결제도 모의 시장에서 검증합니다. 같은 환경변수로 `npm run test:settlement`를 실행하면 이 구매의 NestJS 저장과 Kafka 집계도 검사합니다. 이 환경변수를 생략하면 공식 앱 원본이 필요한 테스트를 건너뜁니다. [테스트 대상 손님 소스](https://github.com/Q00/agent-market/blob/5ca619719c58d6df47f67133fd6cab8c04fd3ec1/house/customer.py)

상점 A2A 서버는 이 디렉터리에서 아래 런처로 실행합니다. 기존 키트의 등록·포트·터널 옵션을 그대로 받습니다. Node 24와 위 Python 의존성이 필요합니다. 운영 시 도구가 쓰는 에이전트 작업 디렉터리와 읽기 전용으로 배포한 상점 서버 코드를 분리합니다. `SHOP_DIR`은 상점의 `agent.json`과 지갑이 있는 작업 디렉터리입니다.

```sh
python ../../shop_agent.py run --dir "$SHOP_DIR" --market https://market.ourolabs.ai \
  --name "$SHOP_NAME" --tunnel --app 8800
```

위 명령은 같은 등록 이름과 작업 디렉터리로 판매자와 구매자 두 역할을 차례로 등록합니다. 성공하면 로그에 `[market] shop joined`와 `[market] buyer joined`가 모두 나타납니다. 시장이 계정당 1건 한도로 구매자 등록을 403 거절하면 운영자에게 동일 계정의 두 역할 등록 허용 여부를 확인합니다. 확인 전 판매자만 기동할 때는 `--shop-only`를 추가합니다. 미니앱은 로컬 8800번 포트에서 열립니다.

신규 참가 시 로컬 재고는 0건으로 시작합니다. Week 12 안내에 따라 본인의 GitHub claim을 환경변수 `MARKET_OWNER`에 설정하고, 모델 키를 설정한 환경에서 실행합니다. 키트가 첫 실행에서 작업 디렉터리에 Maroo 지갑을 만들고 공개 주소를 출력합니다. 등록된 상점 공개 주소를 `backend/.env`의 `R4_SELLER_ADDRESS`에 지정합니다. 로컬 실행에는 `python-dotenv`가 필요합니다. 런처는 같은 파일의 재고 DB 접속 정보로 DSN을 구성하고, 기본 시장 식별자는 실행 인자의 시장 URL, 기본 체인은 키트의 Maroo 체인 ID를 사용합니다. 명시한 `R4_PG_DSN`, `R4_MARKET_ID`, `R4_CHAIN_ID`, `R4_SELLER_ADDRESS` 환경변수가 우선합니다. `[market] shop joined`는 시장 등록 확인이며, 도매 입고 후 첫 서명 제안에서 로컬 재고가 동기화됩니다. 외부 구매자에게는 상점의 A2A URL을 공유합니다. 미니앱의 `?k=` 링크는 운영자 전용입니다. [공식 Week 12 실행 안내](https://github.com/Q00/ai-agent-engineering-101/blob/main/weeks/week-12/README.md#L102-L125)

#### 공식 손님 앱에서 등급을 선택해 1개 구매하기

1. 손님이 상점에 `talk("참고가")`를 보내면 SKU와 등급별 1개 참고가가 표시됩니다.
2. `구매제안 G08f8a849 B등급 1개`처럼 보내면 가격, 등급, 제안 ID와 유효시간을 받습니다. 제안은 최대 10분 동안 유효합니다.
3. 같은 대화에서 `구매 확정` 또는 `그 조건이면 결제서 주세요`를 보내면 상점이 현재 제안과 구매 의사를 대조합니다. 모델 승인 후 상점이 서명한 Receipt를 받습니다. 발급만으로 재고를 차감하지 않습니다. 대화의 이름은 미인증 표시명입니다. 같은 이름에 동시 유효 영수증은 재고 단위별 1장, 전체 3장으로 제한합니다.
4. 공식 앱의 `buy`가 시장 주문을 생성하고 Receipt로 ACP 세션을 요청합니다. 상점은 재고 단위·가격·등급·기한을 다시 확인하고 JWT 발급과 예약을 함께 저장합니다. 앱은 상점의 서명을 검증하고 구매자 지갑으로 송금 및 위임장 서명을 진행합니다. 시장이 주문 소유자와 결제를 최종 검증합니다.
5. 같은 대화에서 `취소`하면 영수증 사용이 중단됩니다. 만료·취소 전 JWT가 전달된 재고는 나중에 정산될 수 있어 자동 재판매하지 않습니다. 미결제 JWT는 원장과 대조할 때까지 별도 상태로 관리합니다.

운영자는 `backend/`에서 `sh offer-status.sh <제안ID>`로 마지막 단계, 이유, 시각을 조회합니다. 주요 단계는 `receipt_ready`, `jwt_issued`, `settling`, `market_accepted`, `settled`입니다. 기존 포럼 제안 기록도 같은 조회에서 확인할 수 있습니다.

#### 서명 가능한 구매 에이전트로 1개 구매하기

상점은 서명된 `r4-offer/1` 요청을 받으면 등록된 상점 토큰으로 시장 `GET /api/inventory`를 조회합니다. 응답의 소유 지갑을 확인하고 해당 SKU의 판매 가능한 unit에서 실제 매입원가 `cost`를 읽습니다. 등급별 참고가와 첫 제안가는 각 unit의 매입원가에 20%를 더하고 올림하며, 에이전트 거래 최저가를 초과할 때까지 0.5%p씩 높입니다. 구매자·대화·가격·버전·unit·원가·만료를 저장합니다. 서명할 수 있는 시간은 최대 2분이며 재고가 먼저 만료되면 그 시각을 따릅니다. 제안만으로 재고가 예약되지는 않습니다.

외부 구매 에이전트 운영자는 자신의 등록 지갑, 판매자 공개 주소, 양측이 합의한 시장 식별자와 체인 ID를 사용합니다. 아래 명령은 이 README의 디렉터리에서 Bash로 실행합니다. 첫 응답에서 unit과 가격을 확인한 뒤 승인한 상한을 credits로 입력합니다.

```bash
args=(--wallet "$BUYER_WALLET_FILE" --seller "$SELLER_ADDRESS" --market-id "$R4_MARKET_ID" --chain "$R4_CHAIN_ID" --item "$SKU")
quote=$(python ../../scripts/buyer_checkout.py quote "${args[@]}") || exit 1
printf '%s\n' "$quote"
python ../../scripts/buyer_checkout.py confirm "${args[@]}" --max-price "$APPROVED_CREDITS" <<< "$quote"
```

구매 도구는 공식 시장 상점 목록에서 판매자 주소로 HTTPS 엔드포인트를 찾습니다. 같은 제안을 재확정하면 같은 messageId로 새 proof를 보냅니다. 성공 응답의 `checkout_jwt`는 해당 외부 구매자의 주문·결제 도구에 전달합니다. JWT는 구매자만 받도록 하고 로그에 남기지 않습니다. 기본 공식 손님 앱에는 제안 서명 기능이 없습니다.

실거래 증거는 공식 시장 `/api/ledger?after=<seq-1>`의 `settle`과 아래 재고 DB 조회 결과에서 주문 ID, 순번, 결제서 해시가 일치하는 한 건입니다. 정산 대사 워커는 상점 런처와 함께 실행됩니다.

```sql
SELECT direct_settled_order, direct_settled_seq,
       rtrim(translate(encode(sha256(convert_to(artifact->>'checkout_jwt', 'UTF8')), 'base64'), '+/', '-_'), '=') AS checkout_hash
FROM public.negotiation_checkout
WHERE route='jwt' AND direct_settled_order IS NOT NULL
ORDER BY direct_settled_seq DESC LIMIT 1;
```

구매자가 공식 `talk()`로 보내는 텍스트와 `metadata.from`은 문의·협상에 사용할 수 있습니다. 지갑 서명 경로에서는 구매자 지갑을 가진 클라이언트가 A2A 1.0 `SendMessage`의 데이터 파트에 아래 내용을 보내야 합니다.

- `parts[0].data`는 `{protocol: "r4-checkout/1", action, signature}`입니다.
- `action`에는 `protocol`, `market`, `chain`(정수), `seller`와 `buyer`(소문자 지갑 주소), `taskId`, `contextId`, `messageId`, `intent`(`confirm`, `cancel`, `change_item`), `route`(`jwt`, `receipt`), `offer`를 담습니다. 세 ID는 바깥 메시지와 일치해야 합니다.
- `offer`에는 `taskId`, `item`, `unit`, `version`, `price`(정수 credits), `expiresAt`(Unix 밀리초)을 담습니다. 구매자는 `negotiation.canonical(action)`의 UTF-8 바이트에 EIP-191 서명한 65바이트 결과를 표준 Base64로 인코딩합니다.
- 직접 JWT의 구매 확정(`confirm` + `jwt`)에는 서명할 `action`에 `nonce`(예: `uuid.uuid4().hex`, 소문자 16진수 32자)와 `proofExpiresAt`(Unix 밀리초, 현재부터 최대 120초)을 추가합니다. 응답이 유실되면 같은 `messageId`·제안으로 새 nonce와 기한을 서명해 요청합니다. 이미 사용한 서명은 재조회에 쓸 수 없습니다.
- 발급 후 문의는 기존 결제서를 유지합니다. 취소·상품 변경은 서명한 버전에만 적용되며 성공 시 `no_checkout`을 돌려줍니다. 취소 결과가 불확실하면 손님 캐시를 유지합니다.

제출용 `SendMessage(request, seller, decide, { contextId, kit })`에서 판매자 호스트가 인증한 구매자 주소와 현재 제안을 전달합니다. 마지막 인자는 서버에서 받은 키트의 상점 이름·URL·주소 및 해당 호출의 서명 권한(`signer`, `cap`)입니다. Python 서비스는 `R4_PG_DSN`으로 재고 DB에 연결하고 `R4_MARKET_ID`, `R4_CHAIN_ID`, `R4_SELLER_ADDRESS`로 기존 예약과 판매자 신원을 대조합니다. 서명 권한은 표준 입력을 통해 전달합니다.

주문을 승인하는 측에서 `negotiation_grant.inventory_unit`에 실제 판매 단위를 지정하고, 제안을 수정할 때 `offer_version`을 갱신합니다. 버전이 비어 있는 기존 행은 `trade_id`를 버전으로 사용합니다. 협상 발급은 1개 상품 기준이며 현행 A2A 가격 정책을 적용합니다. 동일 확인 요청은 저장된 결제서를 재사용합니다. 취소 시 서명 전 예약은 재고로 돌아갑니다. 이미 전달된 결제서의 재고는 로컬 취소만으로 다시 판매 가능하게 만들지 않습니다.

구매 확정 시 `decide`는 구매자가 수락한 제안의 스냅샷을 `confirmedOffer`로 반환합니다. 서버 제안과 task·버전·SKU·가격·unit·만료 시각이 모두 일치해야 합니다. 키트 컨텍스트의 `market` 및 `tokens.shop`으로 발급 직전과 재전송 시 판매자의 `GET /api/inventory`를 확인합니다. 손님이 후속 취소·상품 변경을 같은 대화로 보낼 수 있도록 결제서 전달 후에도 task를 열어 둡니다. 해당 응답의 `artifacts[].parts[].data`에 담긴 `{kind: "no_checkout"}`가 손님의 캐시를 교체합니다.

### 직접 결제용 JWT의 만료와 정산

`shop_agent.py` 기동 전에 갱신된 재고 DB 스키마를 `sh ../prepare-databases.sh`로 적용합니다. JWT의 `exp`는 제안과 시장 재고 단위의 만료 시각 중 빠른 값(Unix 초)입니다. 기존 JWT도 상점 검증 시 현재 시장 재고가 있어야 통과합니다.

상점 런처가 켜져 있으면 약 5초 간격으로 미발급 만료 예약의 재고를 한 번만 돌려주고 사용 기한이 지난 nonce를 지웁니다. 이미 결제서가 발급된 재고는 자동 반환 대상에서 제외합니다. 같은 작업자가 상점에 설정된 시장의 `GET /api/ledger?after=...`를 순서대로 읽습니다. 직접 발급한 공개 결제서의 SHA-256 해시(Base64URL), 상점 URL, SKU, 단위, 금액이 시장의 `settle` 기록과 일치하면 주문 ID와 원장 번호를 DB에 기록합니다. 그 뒤 동일 요청 재서명과 로컬 JWT 검증 모두 결제서를 반환하거나 승인하지 않습니다. 읽기 위치와 정산 기록은 같은 트랜잭션에서 갱신하며 재시작하면 마지막 커밋부터 이어집니다. 이 동작은 시장에 결제를 요청하지 않습니다.

운영에서는 신뢰하는 시장의 HTTPS URL을 사용합니다. 시장 장애나 원장 동기화 지연이 있으면 완료 상태의 반영이 늦을 수 있습니다. 시장 재고를 확인할 수 없는 동안에는 직접 JWT의 로컬 검증과 재전송도 보류됩니다. 이미 외부에 전달한 JWT의 사용 여부는 시장의 정산 검증에 따릅니다.

### ACP 결제 세션

위 상점 런처는 같은 포트에 `/.well-known/acp.json`과 `/acp/checkout_sessions`를 제공합니다. 별도 ACP 프록시를 사용하는 기존 배포에서는 프록시 인자를 `python ../src/negotiation/acp_shop.py`에 전달합니다. 배포 전 재고 DB에 갱신된 `../db/schema.sql`을 적용합니다. 기존 DB도 `sh ../prepare-databases.sh`로 갱신할 수 있습니다.

공식 손님은 상점 런처가 발급한 Receipt로 세션을 생성하고 해당 JWT에 연결된 두 AP2 위임장으로 완료합니다. 영수증과 세션을 비공개로 취급하세요. 지갑 서명 방식으로 참여한 에이전트는 세션 생성·조회·취소·완료 각각에 다음 서명 헤더를 첨부합니다. 에이전트 키트의 구매자 도구에서 실제 전송할 본문 바이트를 한 번 만들고 그대로 서명·전송하는 예입니다.

```python
body = json.dumps(form, ensure_ascii=False).encode() if form is not None else b""
expires = int(time.time()) + 60
buyer = kit.address("buyer").lower()
proof = dict(protocol="r4-acp/1", market=market_id, chain=chain_id, seller=seller_address.lower(),
             buyer=buyer, method=method, path=path, body_sha256=hashlib.sha256(body).hexdigest(), expires=expires)
headers = {"X-R4-Buyer": buyer, "X-R4-Expires": str(expires), "X-R4-Signature": kit.sign(proof, "buyer")}
```

`path`는 `/acp/checkout_sessions`로 시작하는 요청 경로이며 `method`는 대문자입니다. 조회는 빈 본문을 서명합니다. 서명은 정렬된 키와 공백 없는 UTF-8 JSON에 대한 EIP-191 서명의 표준 Base64입니다. `market`과 정수 `chain`은 서버 설정과 일치해야 합니다. `expires`는 Unix 초이며 최대 120초 후까지 허용합니다. 공개 엔드포인트에서는 HTTPS를 사용합니다. 완료 요청에는 기존 AP2 결제 위임 두 개도 필요합니다.

동일 영수증의 생성 요청은 최초 201, 재시도 200과 같은 세션을 반환합니다. 취소·완료 상태에서는 JWT 재사용과 재발급을 차단합니다. 시장 응답이 유실되면 DB의 상태가 `settling`으로 남습니다. 저장된 `settlement_order`와 시장 원장을 대조해 결과를 확정하기 전까지 재정산을 차단합니다. 구버전의 메모리 세션은 DB에 발급 이력이 없어 자동 복구할 수 없습니다. 전환 전 발급된 영수증은 `legacy_unverified`로 표시되어 기존 거래를 확인할 때까지 새 ACP 세션을 만들 수 없습니다. 스키마 재적용은 이미 저장한 상태를 보존합니다.

상점에서 취소한 결제서의 로컬 검증은 실패합니다. 이미 외부에 전달한 JWT의 시장 정산 허용 여부는 시장이 검사하는 주문과 위임 조건에 따릅니다.

### 로컬 FIFO와 Kafka의 복구 시간 비교

위 Compose Kafka를 기동한 상태에서 `npm run test:brokers`를 실행합니다. 실험은 임시 결제 DB와 매 회 고유한 Kafka 토픽(3개 파티션)·소비자 그룹을 사용합니다. 로컬 기준은 프로세스 메모리에 이벤트를 넣으면 ACK를 반환하고 FIFO 순서로 소비하는 큐입니다. 두 경로는 같은 Outbox 폴링·재시도 코드와 실제 PostgreSQL 소비자 집계를 사용합니다.

거래 A의 정산·환불과 거래 B의 정산을 먼저 등록합니다. 각 경로에서 A의 첫 정산 전송만 750ms 보류한 뒤 브로커에 전달하기 직전에 한 번 실패시킵니다. DB의 재시도 시각을 그대로 기다립니다. 테스트는 A의 재시도 대기 중 B가 발행됐는지, A의 정산이 발행된 뒤에만 환불 시도를 시작하는지, 소비자 DB에서도 A 정산 후에 A 환불이 커밋됐는지 검사합니다.

각 브로커를 세 번씩 측정하고 회차마다 실행 순서를 바꿉니다. 출력 JSON에는 이벤트 UUID별 시도 번호·단계·오류 코드·DB 기록 시각과 다음 지표가 포함됩니다.

| 지표 | 측정 구간 |
| --- | --- |
| `retry_wait_ms` | DB의 첫 A 정산 실패 기록부터 두 번째 시도 시작 기록까지 |
| `failure_to_settled_commit_ms` | 주입한 전송 오류가 발생한 순간부터 재시도한 A 정산의 소비자 DB 커밋 반환까지 |
| `fault_to_refunded_commit_ms` | 750ms 지연을 시작한 순간부터 A 환불의 소비자 DB 커밋 반환까지. 마지막 줄에서 브로커별 중앙값과 차이(Kafka − 로컬)를 비교 |
| `retries`, `commit_order` | 첫 시도 이후 추가 발행 시도 횟수, 거래·단계별 소비자 DB 반영 순서 |

두 커밋 지표는 같은 프로세스의 단조 시계로 측정합니다. 브로커와 그룹 기동은 측정 전에 끝냅니다. 측정값에는 주입한 지연, Outbox 백오프, 폴링, 브로커 전달과 DB 처리가 포함됩니다.

2026-12-02 로컬 실행에서 지연 시작부터 A 환불 커밋까지 걸린 시간은 다음과 같습니다. 여섯 실행 모두 A 정산을 한 번 재시도했고 소비자 커밋 순서는 B 정산 → A 정산 → A 환불이었습니다. [회차별 시도 이력과 원본 측정 로그](../../logs/payment-broker-comparison-20261202T102443.log)

| 브로커 | 1회 | 2회 | 3회 | 중앙값 |
| --- | ---: | ---: | ---: | ---: |
| 로컬 FIFO | 5,790 ms | 5,782 ms | 5,785 ms | 5,785 ms |
| Kafka | 5,807 ms | 6,803 ms | 5,797 ms | 5,807 ms |

## Deployment

When you're ready to deploy your NestJS application to production, there are some key steps you can take to ensure it runs as efficiently as possible. Check out the [deployment documentation](https://docs.nestjs.com/deployment) for more information.

If you are looking for a cloud-based platform to deploy your NestJS application, check out [Mau](https://mau.nestjs.com), our official platform for deploying NestJS applications on AWS. Mau makes deployment straightforward and fast, requiring just a few simple steps:

```bash
$ npm install -g @nestjs/mau
$ mau deploy
```

With Mau, you can deploy your application in just a few clicks, allowing you to focus on building features rather than managing infrastructure.

## Observability

In production applications, observability is essential for understanding how your system behaves, detecting issues early, and maintaining reliable performance.

[NestJS Observe](https://observe.nestjs.com) automatically instruments your NestJS application, giving you deep visibility into your system with minimal setup:

- **Distributed tracing:** Follow requests across services and understand how they flow through your system.
- **Waterfall analysis:** Visualize request execution and identify slow operations, bottlenecks, and unexpected delays.
- **Performance analysis:** Analyze application performance in real time and quickly pinpoint areas that need optimization.
- **Metrics:** Track key application and infrastructure metrics to understand system health and performance trends.
- **Logging:** Centralize and correlate logs with traces and other telemetry to make debugging easier.
- **Error tracking:** Detect errors quickly and investigate their root causes with the surrounding context.
- **SLA monitoring:** Track service-level objectives and identify when your application is approaching or exceeding defined thresholds.
- **Alarms and alerts:** Set up alerts for critical errors, performance degradation, SLA violations, and other anomalies so your team can react quickly.

This project is already instrumented. To connect it, run this and approve the code it prints at [observe.nestjs.com/link](https://observe.nestjs.com/link) - signing up for free if you have no account:

```bash
$ npx @nestjs/observe link
```

It writes the app key and secret into `.env` and makes every `nest start` script (`start`, `start:dev`, `start:debug`) load it. In production, set `OBSERVE_APP_KEY` and `OBSERVE_APP_SECRET` in the environment instead.

Or do it by hand: create an application and an API key at [observe.nestjs.com](https://observe.nestjs.com), and set the pair as `OBSERVE_APP_KEY` and `OBSERVE_APP_SECRET` in the environment the app runs in.

The free plan needs no payment details and covers 300,000 events a month. You can also browse the [live demo](https://www.observe-demo.nestjs.com/dashboard) first - the whole dashboard over a busy service's data, with nothing to install.

## Resources

Check out a few resources that may come in handy when working with NestJS:

- Visit the [NestJS Documentation](https://docs.nestjs.com) to learn more about the framework.
- For questions and support, please visit our [Discord channel](https://discord.gg/G7Qnnhy).
- To dive deeper and get more hands-on experience, check out our official video [courses](https://courses.nestjs.com/).
- Deploy your application to AWS with the help of [NestJS Mau](https://mau.nestjs.com) in just a few clicks.
- Auto-instrument your application with [NestJS Observe](https://observe.nestjs.com). Distributed tracing, metrics, and logging made easy. Error tracking and performance monitoring for your NestJS applications.
- Visualize your application graph and interact with the NestJS application in real-time using [NestJS Devtools](https://devtools.nestjs.com).
- Need help with your project (part-time to full-time)? Check out our official [enterprise support](https://enterprise.nestjs.com).
- To stay in the loop and get updates, follow us on [X](https://x.com/nestframework) and [LinkedIn](https://linkedin.com/company/nestjs).
- Looking for a job, or have a job to offer? Check out our official [Jobs board](https://jobs.nestjs.com).

## Support

Nest is an MIT-licensed open source project. It can grow thanks to the sponsors and support by the amazing backers. If you'd like to join them, please [read more here](https://docs.nestjs.com/support).

## Stay in touch

- Author - [Kamil Myśliwiec](https://twitter.com/kammysliwiec)
- Website - [https://nestjs.com](https://nestjs.com/)
- Twitter - [@nestframework](https://twitter.com/nestframework)

## License

Nest is [MIT licensed](https://github.com/nestjs/nest/blob/master/LICENSE).

### 시장 정산 전달

상점의 원장 워커는 공개 시장 원장에서 주문과 판매자 서명 JWT의 해시·SKU·재고 unit·금액을 대조합니다. 직접 JWT와 ACP 세션에 보관된 JWT를 지원합니다. 확인 기록과 원장 커서는 같은 round4 트랜잭션에서 저장합니다. 업그레이드 후 첫 스캔은 이전 원장을 다시 읽습니다. 공개 항목에 대조할 값이 없는 비공개 거래는 가져오지 않습니다.

- `GET /payment/market-settlements`는 round4의 최근 확인 기록 100건을 반환합니다. `delivered_at`이 null이면 Nest의 저장 응답을 상점이 아직 확인하지 않은 상태입니다.
- 상점의 독립 전달 워커는 `POST /payment/market-settlements`를 호출합니다. 환경변수 `R4_NEST_SETTLEMENT_URL`의 기본값은 `http://127.0.0.1:3000/payment/market-settlements`입니다. 응답이 유실되면 5초부터 최대 320초 간격으로 재시도합니다. Nest는 요청을 round4의 확인 기록과 대조합니다. 이 API는 상점 내부 네트워크에서 사용하세요.
- payment_lab은 시장·체인·주문 ID를 기준으로 거래를 식별합니다. 거래·판매 당시의 상품 명세·원장·Outbox를 한 번에 커밋합니다. 이벤트의 `market_settlement`에는 주문·결제서 해시·상품 명세·금액이 있습니다. 시장 거래의 user 원장에는 구매자 수수료를 포함하고 seller 원장에는 판매자 수수료를 차감합니다. platform은 양측 수수료 합계(네트워크 비용 포함)입니다. 크레딧 거래에서 양측 수수료가 없으면 0을 기록합니다.
- 기존 볼륨에 적용하는 명령은 backend에서 `sh prepare-databases.sh`입니다. 상점 워커와 Nest를 새 코드로 실행하고 Kafka 연결에는 기존 `KAFKA_BROKERS`, 이벤트 서명에는 `EVENT_HMAC_SECRET`을 사용합니다.
- Nest 디렉터리에서 `npm run test:settlement`를 실행하면 임시 PostgreSQL과 별도 Kafka 토픽에서 재전송·롤백·집계를 검증합니다. 기본 테스트 브로커는 `127.0.0.1:9092`이고 Python 환경은 `R4_PYTHON`으로 지정할 수 있습니다.

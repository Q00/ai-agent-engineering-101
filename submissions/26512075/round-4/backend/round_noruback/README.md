# Round 4 백엔드 (NestJS)

> **DB 비공개 안내**
>
> 정책상 운영 데이터베이스와 저장된 데이터, 접속 정보는 공개하지 않습니다. 로컬 실행에는 별도의 테스트용 DB를 사용하세요.

## 로컬 실행

Node.js 24, npm, Docker Compose v2를 사용합니다. 실행 전에 `backend/.env`에 `DB_PASSWORD`를, `backend/.env.payment`에 `PAYMENT_DB_PASSWORD`, `PAYMENT_DATABASE_URL`, `EVENT_HMAC_SECRET`을 설정합니다.

저장소 루트에서 실행합니다.

```sh
cd submissions/26512075/round-4/backend/round_noruback
npm ci
sh ../prepare-databases.sh
npm run start:dev
```

기본 주소는 `http://localhost:3000`입니다. 재고 DB는 [GET /database](http://localhost:3000/database), 결제 DB는 [GET /payment](http://localhost:3000/payment)에서 확인합니다. Kafka 워커는 `KAFKA_BROKERS`를 설정한 경우에만 실행됩니다.

## 폴더 구조

```text
backend/
├── compose.yaml            # 재고 DB, Kafka, Redis
├── compose.payment.yaml    # 결제 DB
├── prepare-databases.sh    # DB 기동 및 SQL 적용
├── db/schema.sql           # 재고 스키마
├── migrations/             # 결제 마이그레이션
├── src/negotiation/        # 상점 협상 및 결제 연동
└── round_noruback/
    ├── src/
    │   ├── main.ts         # 서버 시작
    │   ├── app.module.ts   # 환경 설정 및 모듈 등록
    │   ├── database/       # 재고
    │   ├── cache/          # 캐시
    │   ├── contracts/      # 계약
    │   ├── payment/        # 결제 및 정산
    │   └── outbox/        # 발행할 이벤트 관리
    └── test/               # E2E 및 복구 테스트
```

# 부모 인계 — frame parser

- Opus exact `claude-opus-5-5` 원저자. 최초 10-turn 종료 시 source patch/test/driver 아티팩트까지 작성되어 Hermes가 driver를 적용. 독립검증에서 fixture endpoint assertion 오류와 parser 추가 hardening 필요를 확인하여 Opus 2-turn 추가 수정. 10-turn 제한 준수라고 주장하지 않음. 최종 result 누적 cost $1.04806(초기 $0.8101786 포함), $1.50 이내.
- JSONDecoder.raw_decode로 top-level 필드를 순차 읽고 완전한 args 문서만 추출. args.data object는 원문 substring, JSON string은 원래 decoded string을 보존. 괄호 append/jsonrepair/금융식별자 변경 없음. partial 사용/원문 SHA/data SHA가 HMAC 대상 trail에 포함.
- 원본 capture 2개 byte 불변. fixture는 stage1_text만 복사. 서비스 실제 SDK Model.complete의 HTTP를 mock한 두 단계 양성, HMAC verify, 악성 중복키/잘림/nonce/fake quoted key/두 번째 action negative 포함. 기존 23개 + 신규 14개 = 37개.
- `FRAME_PARSER_FIX_PARENT_PACKET.json` argv는 실행하지 않은 단일 제안. route template 모두 false. checkout child 종료 후 전체 manifest 재계산 필수. 기존 snapshot은 소스 binding으로 재사용 불가. 부모 별도 승인/ownership 확인/reload 후 fresh prepare→--decide. quote/pay/forge/execute 승인 없음.

## 추가 Stage1 readiness 요청: 이번 turn 예산 소진으로 보류

현재 sealed snapshot facts에 실제로 `known_ready_skus`, `known_ready_skus_are_policy_restriction`, `price_readiness` 키가 존재함을 read-only 확인. 이번 parser 수정은 build_query_messages 변경 없음.

부모의 후속 최소 Opus 수정안:
1. `build_query_messages(kit, snap, posts, nonce, facts=None, catalog=None)` optional 인자. DecisionService가 이미 검증한 동일 `raw['facts.json']` decode 및 동일 snapshot catalog를 전달. 새 외부 파일/현재 mutable 상태를 prompt에서 직접 읽지 않기.
2. facts의 known_ready_skus를 catalog SKU exact join하여 `{sku,name,kind}` 사실만 구성. 임의 선택/키워드 prefilter/수량상한/가격전략 추가 금지. 관련 snapshot readiness 사실과 SHA를 user 메시지에 함께 넣기. 전체 buyer 원문은 그대로 모두 유지.
3. 현재 부모 검증 MAIN_CURRENT_PREPURCHASE_READINESS.json은 Ge7c7a1f6/Gee21123c/Gfb75cab6 실행준비 true, 김치 G02f9f99c 별도 route false라는 사용자 제공 사실. 이 파일의 정보가 fresh snapshot facts에 신뢰 가능한 경로로 포함되게 하는 변경은 snapshot producer 소유자에게 별도 인계(내 소유 CLI 변경 금지). 과거 snapshot이 최신 readiness라고 가정하지 않기.
4. user turn에 실제 목표를 정확히: '전체 원문과 실행 준비 사실을 함께 해석하여 실제 수요가 확인된 품목을 잔여 100 한도 안에서 즉시 여러 개 매입할 결정을 지원한다. knownReady는 정책 제한이 아니며 없는 수요를 만들지 않는다.' 실행 readiness와 수요 증거를 구분하고 최종 SKU/검색어/수량/가격은 Market 모델이 판단. parser의 금융 validator/cap/TTL/HMAC/source binding 보존.
5. 동일 snapshot exact join 및 정보부재 optional 동작 tests를 추가하고 새 sourceManifest 계산. 이번 parser만의 green을 readiness 추가 구현 완료로 보고하지 않기.

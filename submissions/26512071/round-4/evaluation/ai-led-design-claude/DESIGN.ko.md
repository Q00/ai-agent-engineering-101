# AI 주도 고객 상담 + 결정적 거래 도구 설계

## 관찰된 실패 (RED, `test_customer_desk.py::LegacyRedBaseline`, `public-recovery-claude/purchase-diagnostic-results.json`)
A2A 입구는 `shop_checkout_status@36` → `@34` 키워드 핸들러였다. AI보다 **앞에서** 다음이 결정됐다.
- `@34` `info(sku=None)`: 카탈로그 첫 상품(커튼, 136900)과 첫 미래 유닛(김치 SKU)을 SKU 대조 없이 결합 → '김치 살게요', '상품 목록과 가격'에 커튼 이름과 가격을 김치 SKU로 답했다.
- 부분 문자열 `구매` = 구매 의도로 판정 → 19:07 조건부 문의('…조건이 맞지 않으면 구매하지 않을게요', data=None)는 `buy_requires_data_task`로 즉시 거절됐다.
프롬프트 문제가 아니라 **라우팅과 데이터 결합 구조**의 문제였다.

## 새 구조 (책임 분리)
```
A2A → agent_kit Agent.execute → toolbox.handler('a2a')
      └ DeskToolbox(market_runtime.py, 소유 런타임)가 'customer_desk' 반환 (forge 도구 아님)
        → customer_desk.Desk.handle
           1) facts : 인증 /api/inventory + /api/catalog를 매 메시지마다 새로 조회하고 unit.sku == catalog.sku로 정확히 결합
                      만료 유닛 제외, 비식품(expiry None)은 포함, 내구 예약 원장(checkout_state_v3, kimchi_checkout_state_v1)에 있는 유닛은 checkout 불가로 표시
           2) AI    : 공식 market Model(전용 인스턴스, 동일 transport와 auth, AGENT_LLM_BASE=market) 1회 호출
                      system = kit.WORLD+'\n\n'+kit.FORMAT (모델 데스크 계약), user = 상담 지침 + FACTS + 압축 이력 8턴 + 고객 메시지
                      출력은 공식 reply 액션 {text, offer: unit|null, checkout: unit|null}
           3) code  : offer/checkout은 unit id만 받는다. 가격, 등급, SKU는 FACTS에서 코드가 채운다.
                      checkout은 (a) 같은 task에서 데스크가 이전에 동일 조건으로 제안했거나(서버 측 이력의 'you' 항목만 인정)
                      (b) 구매자가 sku, price, grade/claim, qty=1을 정확히 구조화 데이터로 보낸 경우에만 진행한다. 아니면 조건을 보여 주고 확인을 묻는다.
                      서명은 agent가 forge한 kimchi_customer_checkout에 위임한다(새로 재검증, 잠금, 서명 전 RESERVED 저장, task 단위 멱등, 유닛 배타).
```
- 키워드 게이트 없음: 모든 문장이 AI에 도달한다. 거절이나 조건부 표현은 대화일 뿐이고, 결제는 코드 게이트를 통과해야만 가능하다.
- 모델 실패 시: 근거 재고 목록만 안내하는 fallback(`desk=fallback`, input_required)으로 답하고 checkout은 하지 않는다. fallback은 AI 응답으로 표기하지 않는다.
- 응답 시간: Mind run loop(forge, 80 s A2A_WAIT)와 분리된 A2A 스레드에서 처리한다. 메시지당 60 s 예산, 모델 timeout ≤ 57 s(Cloudflare 100 s 이내).
- 레거시 `shop_checkout_status`, `shop_customer_gateway`, `shop_inquiry`: 목록에서 숨기고 호출을 거부한다. Mind 컨텍스트에 MIND_NOTE를 추가했다. 도구 파일 자체는 수정하지 않았다.
- 운영 메모리: 데스크 턴도 `ops_memory.guard(..., {'handles':['a2a']})`로 기존 a2a 핸들러와 같은 경로로 수집한다.

## 어느 권한이 이기는가
가격, 등급, 남은 시간, SKU는 FACTS(시장 API)가 결정한다. 응답 끝의 `[확인된 조건]` 줄과 `data.offer`도 코드가 생성한다. 판매 가능 여부는 예약 원장이 결정하고, 서명은 forge된 checkout 도구가 결정한다. AI는 해석, 설명, 질문, 제안과 수락 판단만 맡는다.

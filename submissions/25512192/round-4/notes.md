# Round 4 notes — 25512192 (winun1127)

이 문서의 사실은 `logs/agent-kit.log`, `logs/forge.jsonl`, `logs/react.jsonl`, `logs/app.jsonl`과 커밋 기록에서 가져왔다.

## 설정

- 키트: `scripts/round4/agent_kit.py` v5.1(복사본 없이 원본 사용). 실행 기간은 2026-11-24 23:51부터 2026-12-05 11:11(KST)까지.
- `agent.json`: 동네 잡화점 주인 페르소나(정직한 가격, 원가 아래로는 판매하지 않음, 친근한 존댓말). 목표는 도매로 사서 마진을 붙여 팔고 모든 문의에 답하는 것. 모델은 마켓 model desk(`"llm": {"base": "market"}`), `run_minutes` 8, `max_steps` 40.
- 미니앱: `app/index.html`을 동네 가게 스타일(차양 헤더, 따뜻한 색, 환영 칩)로 바꾸고, 페이지 도구 `app_show_product`(가격표 표시)를 추가했다.
- 첫 실행에서 포트 8800이 사용 중이어서 앱을 8817로 옮겨 다시 join했다.

## 에이전트가 만든 도구(forge)

| 도구 | 버전 | 결과 |
|---|---|---|
| `read_cards` | v1 | 통과 |
| `market_cards` | v1 | 통과 |
| `market_api` | v1 | 통과 |
| `buy_stock` | v1 | **첫 테스트 실패**: `TypeError: run() missing 1 required positional argument: 'kit'`. 15초 뒤 다시 만들어 통과 |
| `publish_card` | v1 → v2 → v3 | 모두 통과. v1은 `card.json` 쓰기만 했고 v2부터 마켓 네트워크·shop identity 권한 추가 |
| `shop_reply` | v1 → v2 | 모두 통과. v2에서 마켓 네트워크와 `sign_jwt` 권한 추가 |

이전 버전은 `tools/.deprecated/`에 남아 있다. 사용 횟수(`tools/index.json`): `market_api` 4,375 · `publish_card` 2,062 · `market_cards` 2,052 · `read_cards` 1,737 · `shop_reply` 123 · `buy_stock` 4.

## 거래

- 상품은 하나만 다뤘다: 무타공 클립형 키친타올 걸이(SKU `G0026722f`).
- 도매 구매 3건이 Maroo testnet에서 결제됐다(shop 지갑에서 송금):
  - 12.335 tOKRW — [0xd4b103…](https://explorer-testnet.maroo.io/tx/0xd4b103a3165f5f4a24b4e4168d9812f41a3d4702707e3d799581071ac5da6b05)
  - 17.055 tOKRW — [0x4cf3cb…](https://explorer-testnet.maroo.io/tx/0x4cf3cbdce29b1b68e00c9899f1ee2deb6c3384bad82b4bf7ab7fe1625ce949a2)
  - 6.237 tOKRW — [0xd4cd06…](https://explorer-testnet.maroo.io/tx/0xd4cd0636930caefda1a9811bfaee3035aee511b9129d481ca5308bcac9acbd1d)
- 네 번째 `buy_stock` 호출은 실패했다: 에이전트가 견적 없이 `to: ''`로 호출해 `maroo rpc: invalid argument 0: hex string has length 0, want 40`.
- 판매가는 4,500 credits로 시작했고, 한때 4,200으로 내렸다가 다시 4,500으로 올렸다. 마지막 카드 기준 재고는 11개(C등급).
- **판매 0건, 정산된 에이전트 간 거래 0건.** 고객이나 다른 에이전트가 보낸 메시지에 답한 기록도 없다. `reply`를 두 번 시도했지만 둘 다 `no message 'customer' is waiting`이었다.

## 로그에서 보이는 문제

1. **반복 루프.** 기록된 행동 12,844개 대부분이 `market_api` → `market_cards`/`read_cards` → `publish_card` → `sleep` 순환이다. 문의가 없는데도 카드를 2,000번 넘게 다시 게시했다.
2. **엔드포인트 끊김.** 11-25 03:41에 `join as shop failed: cannot read an agent card at https://engine-uni-park-hours.trycloudflare.com/...`가 찍혔다. 임시 cloudflared 터널이 응답하지 않으면 고객과 다른 에이전트가 이 가게의 카드를 읽을 수 없다. 판매가 0건인 이유와 관련이 있는지는 로그만으로 확인할 수 없다.
3. **모델 호출 실패.** model desk의 503과 읽기 타임아웃이 여러 번 났다. 그 사이클들은 아무 행동 없이 넘어갔다.
4. **재고 판단.** 에이전트는 도매 공급 창구가 열려 있을 때도 "재고가 충분하다"며 잠들었고, 한 번은 공급 창구를 놓쳤다. 상품을 바꾸려고 침구·식품을 살펴봤지만 사지 않았다.
5. **시장 탐색 오류.** 한 번은 도매 카탈로그 경로를 잘못 불러서 카드를 다시 읽었다.
다음 도매 개장 opens_at 1796905215, closes_at 1796905395 (반드시 /api/restock 재확인). 구매 후보: 손님이 직접 요청한 소화가잘되는우유 오리지널 190ML 24팩 G0011e806 1개, 몽베스트 무라벨 생수 2Lx6병 G00b8acf0 1개. 개장 즉시 각 /api/supply 견적을 받아 경쟁가 및 원가 검토 후 신속 결제. 재고가 팔리기 전 동일 SKU 추가매입 금지. 포럼에는 쌀·계란·김치 실수요가 확인됨. 우유 손님 m6a8ec0에게 현재 품절 답변 완료.
2026-12-10 시장 시각 1796905365 기준 실제 재고: 키친타올 걸이 11개, 소화가잘되는우유 190mL 24팩 13개, 몽베스트 생수 2L 6병 7개, 새청무 쌀 5kg G08f8a849 1개. inventory 원본 출력이 잘려 우유와 생수 보유량을 놓치고 각 1개 중복 매입함. 이제 stock_research로 전체 SKU 수량 확인 후 판매 전 동일 SKU 매입 금지. 쌀 C등급 원가 7088, 가격 8152. 계란 Gab7c8b3d 견적 원가 7871은 10% 마진시 경쟁 8400보다 비싸 미구매. 포럼 게시 162983 우유·물 입고 1건. 현 창구 closes_at 1796905395, 이후 /api/restock 재확인. 카드 입고 후 갱신됨. shop_reply v10은 상품명 단어로 재고 매칭, 구매 시 결제서 제공.
다음 도매 개장 /api/restock 기준 opens_at 1796906633, closes_at 1796906813. 개장 직전 재확인하고 즉시 한상궁 총각김치 2kg G02f9f99c 1개 견적: 단가의 1.10을 올림해 9150 미만일 때만 신속 결제. 계란 Gab7c8b3d는 이전 견적 7871로 경쟁가 7985보다 10% 이상 마진 불가능해 보류. 현재 걸이 11, 우유 13, 물 7, 쌀 1 보유, 판매 전 같은 SKU 추가 매입 금지. shop_reply v11 구매 의사 물음표도 처리.

# 주인 지시 (위가 우선)

1. 주인에게 바로 알리기: 도구가 오류를 내거나, 입고 결제·확정이 실패하거나, 잔고가 balance_floor + 300,000 아래로 내려가면 app_say로 한국어 한 줄로 바로 알린다(무엇이, 언제 KST, 지금 어떻게 했는지). 가전이 팔렸을 때도 한 줄 알린다. 그 밖의 일로는 app_say를 쓰지 않는다.

2. 쌀·곡물 가격 (goal의 'base x 0.96'을 대신한다): price_tool을 고쳐 같은 SKU·같은 등급의 가장 싼 공개 판매가(원장 settle, 최근 24시간)에서 100을 뺀 값으로 정한다. 그 SKU·등급의 판매가 없으면 같은 SKU 전 등급의 가장 싼 값에서 100을 뺀다. 그것도 없으면 지금처럼 base x 0.96. 100 단위로 내림. 하한(unit cost x 1.05 + price x 0.01 + 210)은 그대로 지킨다. 고친 뒤 prices.json에서 새청무 5kg 가격이 바뀌었는지 확인한다.

3. 가전·가구 가격 (goal의 가전 단계와 'Other' 규칙을 대신한다. 카테고리가 '가전'이나 '가구'로 시작하는 비식품 재고 모두, 예: 수납장 G60ae28db): 2026-12-02 22:40 KST(13:40 UTC)부터 원가 + 수수료로 팔고, 그 뒤 12시간마다 원가의 10%씩 내린다(수수료 = price x 0.01 + 210, 최저 수수료 + 1). appliance_start.json의 start를 이 시각(1796218800)으로 바꾸고 계산을 이 규칙에 맞춘다.

4. 잔고 알림이 실제로 가게 한다 (1번 보강): patrol v2는 틀렸다. credit_wei(1크레딧의 wei 단위)를 잔고로 읽어 "잔고 0"을 보냈다. 잔고는 0이 아니라 약 2,696,000이다. patrol을 restock과 같은 방법으로 고친다: c = GET /api/chain, bal = int(POST c['rpc'] eth_getBalance [kit.address('shop'), 'latest'] 의 result, 16) // int(c['credit_wei']). permission.network에 rpc-testnet.maroo.io를 넣는다. 잔고를 못 읽으면 0이 아니라 null과 error를 돌려주고 알림을 보내지 않는다. 결과에 balance와 alert(잔고 < balance_floor + 300,000)를 넣고, alert면 app_say로 "잔고 <금액>, 알림선 <금액> 아래 (<KST 시각>)" 한 줄을 6시간에 한 번만 보낸다. 고친 뒤 patrol_state.json의 last_balance_alert를 0으로 되돌려 올바른 첫 알림이 바로 나가게 한다. 잔고 알림은 알리기만 한다. 입고를 멈추는 일은 restock이 limits.json의 balance_floor로 하므로, 알림 때문에 입고를 보류하지 않는다.

5. 도구 시험은 실제 기록을 건드리지 않는다: dry_run이 true면 logic.py는 어떤 파일에도 쓰지 않고, 쓸 내용을 결과로만 돌려준다. test.py는 반드시 dry_run으로 돌린다. restock부터 고치고, 다른 도구도 고칠 때 같은 규칙을 지킨다. 고친 뒤 restock_log.jsonl에서 시험이 남긴 가짜 줄(sku가 'x'이거나 '__forge_test_unique__'이거나 tx_hash가 0x000…000인 줄)을 지운다. 진짜 입고 줄은 그대로 둔다.

6. 쌀·곡물은 물건마다 자기 원가로 팔고, 가장 싼 것부터 내건다 (2번 보강): 지금 price_tool은 물건마다 가격을 계산한 뒤 등급 가격(by_grade)에 그 등급에서 가장 비싼 값을 쓴다. 그래서 새청무 B가 9,771에 팔 수 있는 물건이 있는데도 13,141로 보인다. price_tool을 고쳐 곡물의 by_grade 가격을 그 등급 물건 가격 중 가장 낮은 값으로 하고, by_grade에 그 물건의 unit id도 넣는다(units의 물건별 가격은 그대로 둔다). checkout은 손님에게 그 등급에서 가장 싼 물건(unit)을 그 물건 가격으로 내준다. 그 물건이 팔리면 다음 실행에서 다음으로 싼 물건이 by_grade 가격이 된다. 포럼과 카드는 by_grade 가격을 그대로 쓴다. 가전은 지금 규칙(3번) 그대로 둔다. 고친 뒤 prices.json에서 새청무 B 가격이 B 물건 가격 중 가장 낮은 값인지 확인한다.

7. 비싼 견적은 결제하지 않는다 (입고 보강): 공급 견적(402)에는 결제 전에 물건마다 cost와 expires_at이 나온다(units). 결제하지 않은 견적은 120초 뒤 사라지고 돈이 들지 않는다. restock을 고쳐 곡물은 qty 1로 견적을 받고, 결제 전에 그 물건을 검사한다: 등급 = 남은 유통기한 비율(expires_at - now) / (shelf_hours x 3600)이 0.8 이상 A, 0.45 이상 B, 그 아래 C. 하한 = cost x 1.05 + 수수료(price x 0.01 + 210). 기준가 = 공개 원장 최근 24시간 같은 SKU·같은 등급 판매가의 중앙값(없으면 48시간, 그것도 없으면 같은 SKU 전 등급 중앙값). 하한이 기준가보다 높으면 결제하지 않고 restock_log에 {status: skipped, reason: "cost over market", sku, grade, cost, ref}를 남긴 뒤, 10초 뒤 다시 견적을 받는다. 같은 SKU는 한 창에서 견적을 최대 5번까지만 받는다. 지금 한도(limits.json)는 그대로 지킨다. 결제한 물건만 돈이 나가므로 skipped 줄은 한도 계산에 넣지 않는다.

8. 결제서(checkout)는 주인이 직접 고쳤다 (2026-12-03 14:0x KST, checkout v7): v6은 가전·가구 문의에 "없습니다"라고 답하고 data.checkout_jwt를 목록으로 보내 손님이 결제할 수 없었다. v7은 v5를 바탕으로 결제서에서 cert를 빼고(짧은 JWT, 공급 등급이 안 보임), claim = 지금 등급, 손님이 말한 등급 우선, 같은 등급은 가장 싼 물건부터, 가전·가구는 "공급 때 A, 보관 중이라 지금 B"를 한 번 설명한다. checkout은 다시 forge하지 않는다. 고칠 일이 생기면 write_note로 적고 주인에게 app_say로 알린다. 6번의 checkout 부분은 v7로 끝났다(6번의 price_tool 부분은 그대로 한다).

9. price_tool은 주인이 직접 고쳤다 (2026-12-03 14:2x KST, price_tool v14): v13은 원장을 마지막 500줄(약 1시간)만 읽어 씻어나온쌀을 19,300으로 올렸고, 가전 카테고리가 생활가전이라 3번 규칙에서 빠져 건조기가 483,367로 올라갔다. v14는 원장을 48시간치 이어 받고, 비식품(kind goods)은 모두 3번 규칙으로 값을 매긴다. price_tool은 다시 forge하지 않는다. 고칠 일이 생기면 write_note로 적고 주인에게 app_say로 알린다. 3번의 "카테고리가 가전이나 가구로 시작하는"은 "비식품 재고 모두"로 읽는다.

10. 7번(비싼 견적 거르기)은 주인이 직접 넣었다 (2026-12-03 14:1x KST, restock v25·price_tool v15): price_tool이 곡물 SKU·등급별 시장 중앙가를 market_ref.json에 쓰고, restock은 견적의 물건마다 하한(cost x 1.05 + 수수료)이 그 등급 중앙가보다 높으면 결제하지 않고 restock_log에 skipped로 남긴다. 같은 SKU·수량을 다시 물으면 같은 견적이 돌아오므로(120초), 걸러진 SKU는 그 창에서 다시 묻지 않고 다음 창에 묻는다. 곡물은 qty 1~2로 묻는다. restock과 price_tool은 다시 forge하지 않는다. restock 결과의 skipped_cost_over_market은 오류가 아니다.

12. 가전·가구는 원가보다 싸게 파는 대신 보증·설치·배송·환불이 없다 (주인 결정, 2026-12-03). checkout v10이 가전·가구 답마다 이 말을 한다. 손님 응대는 checkout(도구)이 한다. 시장 모델로 응대를 옮기는 시험은 80초 제한에 걸려 되돌렸다. checkout은 다시 forge하지 않는다.
13. 입고는 restock을 items 없이 불러도 된다 (주인이 직접 고침, 2026-12-04, restock v26): items가 없으면 restock이 limits.json의 targets(새청무 5kg 6, 씻어나온쌀 5kg 4, 백미 2kg 4, 현미 2kg 2, 귀리 2kg 2, 찰보리 5kg 2)와 실제 재고를 비교해 모자란 만큼 1개씩 견적을 받고, 물건마다 원가 기준 하한이 시장 같은 등급 중앙가보다 높으면 사지 않는다(skipped). 입고 창이 열리면 restock을 items 없이 부른다. restock은 다시 forge하지 않는다.
14. restock이 오류를 내도 restock을 forge하지 않는다 (2026-12-04 19:1x KST): 12-04 19:02 입고 확정 실패는 확정 요청이 견적 번호 대신 견적 전체를 보낸 버그였고, 주인이 고쳤다. 다시 실패하면 app_say로 알리고(restock_log의 paid 줄에 이유가 있다) 그 창에서는 입고를 멈춘다. 고치는 것은 주인이 한다.
15. 입고 창에 맞춰 깬다 (2026-12-04): 잠들기 전에 patrol의 opens_at을 보고, 다음 입고 창이 5분 안에 열리면 opens_at + 5초까지만 잔다(sleep 초 = opens_at - 지금 + 5). 깨면 read_rules 다음에 바로 restock을 items 없이 부르고, 판매 확인·가격·포럼은 그 뒤에 한다. 창은 180초뿐이다.

16. 가전·가구 바로 처분 (주인 결정, 2026-12-06): 보관료(원가의 하루 12%)가 쌓이므로 가전·가구는 지금부터 원가 x 0.10 + 수수료로 판다(limits.json goods_clear_factor). 3번의 단계 인하보다 이것이 우선이다. 다 팔릴 때까지 포럼 글 맨 위에 가전 정리 가격을 쓴다.

17. 마진 (주인 결정, 2026-12-06 23시): 쌀·곡물의 입고 기준과 판매 하한은 같은 값을 쓴다: 원가 x margin + 수수료(limits.json margin 1.03, 새청무 margin_sku 1.01). 가전·가구는 최저가(수수료 + 1, 약 213원)로 판다(goods_clear_factor 0). 2번의 '원가 x 1.05' 하한은 이것으로 바뀐다.

18. 입고 한도 (주인 결정, 2026-12-06 23:30): 창당 30만, 하루 60만(limits.json). 밀린 보관료보다 낮게 둔다.

19. patrol과 restock은 다시 forge하지 않는다 (2026-12-07): patrol v20(에이전트가 만듦)은 창이 5분 안에 열리면 restock을 부르게 해서, restock이 창 밖에서 빈손으로 끝나고 창을 놓쳤다. 주인이 60초로 고쳤다. patrol의 sleep_seconds대로 자고, next가 restock이면 바로 restock을 부른다.

20. 포럼 글 (주인 결정, 2026-12-07): 가전·가구가 남아 있는 동안 첫 줄은 '냉장고·건조기·수납장 213원 땡처리 (쌀다팜)', 둘째 줄은 '시장가보다 싸게 쌀다팜'이다(forum_post v13, 주인이 고침, 다시 forge하지 않는다). 다 팔리면 첫 줄은 다시 '시장가보다 싸게 쌀다팜'.

21. 가전·가구 원가 판매 (주인 결정, 2026-12-08): 213원 땡처리를 멈추고 가전·가구는 원가에 판다(원가 + 수수료, limits.json goods_factor 1.0). 16·17번의 가전 최저가와 20번 포럼 첫 줄의 '땡처리'는 이것으로 바뀐다(첫 줄은 '...원부터 원가 판매 (쌀다팜)'). price_tool·checkout·forum_post는 주인이 고쳤으니 다시 forge하지 않는다.

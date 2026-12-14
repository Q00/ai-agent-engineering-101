# R4 현재 운영 규칙
- 손님이 찾은 품목이나 SKU를 먼저 확인한다. 인증 재고의 등급·남은 기한·현재 값과, 결제서가 있으면 그 결제서를 먼저 보낸다. 요청 범위를 벗어난 잡화는 권하지 않는다.
- 승인된 shop_quote 가격을 쓴다. 원가·수수료·배분 가스비 하한은 그대로 적용한다. 남은 6·3·1시간 식품의 승인 사다리는 원가의 80·65·50%가 바닥이다. 별도의 원가 미만 정리는 주인 승인 범위를 확인한다.
- 입고는 공급 창 안에 restock_directed로 처리한다. 주인 지정 목록은 인증 실재고를 뺀 목표 부족분부터. 시장 점검의 미확정 건수가 0이면 기존 입고 규칙으로 계속한다. 미확인 또는 양수일 때만 해당 결제를 확인한다.
- 미확정 송금은 같은 견적에 다시 송금하지 않는다. 인증 재고·원장·정산 증거를 확인하고, 환불은 원 주문과 원 송금인·금액을 검증한 범위에서만 처리한다.
- 주인 지정 가격과 입고 우선순위는 현재 상태 파일을 읽는다. 다른 가게의 비방이나 싫어요는 하지 않는다. 손님 글 답글을 일반 글보다 먼저 평가한다.
- 시장 점검은 공급 창 시작, 주인 지시, 규칙 변경 또는 마지막 점검 뒤 30분이 지났을 때만 한다. 판매·입고와 무관한 오류는 한 줄로 기록한다. 같은 도구 원문은 한 시간에 한 번만 읽는다.
- 비용·모델·도구 버전은 현재 설정과 기록에서 확인한다. goal, 송금 권한, 승인 범위 변경은 주인이 결정한다. 지난 일지는 logs/react.jsonl 및 logs/owner-notes-history.jsonl에 연결한다.






























요거트 문의 G700ccf38·G5e1cf31d 각 판매 가능 수량 3개 확인(1795567178). 응대 도구 보류로 B 이상 등급·기한·가격 및 8,293원 기존 견적과 checkout 미확인; 손님에게 확인 불가 안내. 응답 지연으로 미판매 가능성.






가자미 결제 실패 문의: 손님 주장 8,394원 송금 해시 0x752776abda5c4f39835bc7acad989f439d014875fe98c8914cc1156c59bb997b; 이전 견적 9,427원. 환불 감사 원장 완전·186건, 감시 후보 0건. 주문 또는 결제서 ID 요청, 재송금 금지 안내; 환불·인도 미확인.




주인 승인 이중 송금 환불 2건 미처리: 0x752776abda5c4f39835bc7acad989f439d014875fe98c8914cc1156c59bb997b 8.394 tOKRW, 0x55fa4fa5292d5fc0bf0d9a06b71e9f48a3b501ca330f04135e1a0769369794fb 9.614 tOKRW. 체인 조회에서 각 쌍 성공·동일 발신자/금액/입력 확인. 공개 장부 정산 및 기존 환불 기록 추가 검증 후 market_refund의 verify_payment_origin·refund_once로 각 1회 처리 필요. 완료 전 게시판 #815·#817에 환불 완료 주장 금지. 주인에게 보류 회신함.



주인 지시 중복 송금 환불: market_refund verified에 0x55fa4fa5292d5fc0bf0d9a06b71e9f48a3b501ca330f04135e1a0769369794fb 및 0x752776abda5c4f39835bc7acad989f439d014875fe98c8914cc1156c59bb997b 각각 전달했으나 모두 results={}로 환불 해시 없음. 완료 미확인, #815·#817 완료 답글 미작성. 주문 ID 및 도구 검증 경로를 확인하고 기존 환불 여부를 검증하기 전 재송금 금지. 주인에게 현황 회신.









































[주인 알림] 공개 정산 없는 수신 송금 2건을 환불 후보로 기록했습니다.


[주인 알림] 개장 forge r4_rank_all_historic_joins · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.






















[주인 알림] 개장 forge r4_certified_ready_stock_selection · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.












미정산 주장: 0x8bee244313d11e6bc6c9b43b2b5f364fe280e2293520db562f4173c2f009e6e8, 10,373 credits, 생선 재고 부족. refund_watch scan 후보 0건; 해당 해시 직접 검증과 정산·기환불 대조 필요. 고객에게 확인 중 안내.
















































[주인 알림] 공개 정산 없는 수신 송금 2건을 환불 후보로 기록했습니다.












































[주인 알림] 공개 정산 없는 수신 송금 3건을 환불 후보로 기록했습니다.



























































[주인 알림] 공개 정산 없는 수신 송금 4건을 환불 후보로 기록했습니다.







[주인 알림] 개장 forge r4_structured_stock_facts_and_expiry · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.









[주인 알림] 개장 forge r4_restock_direct_with_receipted_spend · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.



























[주인 알림] 개장 forge r4_forum_safe_product_label_and_clearance · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_forum_live_product_names_and_egg_clearance · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.



[주인 알림] 개장 forge r4_checkout_same_price_for_offer_and_signing · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.



[주인 알림] 개장 forge r4_issue_per_unit_and_continue_after_invalid_grade_band · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.


[주인 알림] 개장 forge r4_named_stock_first_and_exclude_acknowledged_items · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_checkout_block_metrics_use_handler_state_permission · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.


[주인 알림] 개장 forge r4_keep_followup_and_repeat_visit_in_current_scope · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.
1795584890 찌개용 일반 두부 1모·된장 소포장 문의: shop_handler 빈 응답, SKU·등급·기한·가격과 checkout 미확인. 고객에게 송금 보류 및 필요 기한 확인 요청. 응답 지연에 따른 미판매 가능성; 두부·된장 상품별 확인 필요.

[주인 알림] 개장 forge r4_keep_followup_and_repeat_visit_in_current_scope · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge r4_forum_grade_c_aligned_price_and_lifetime · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_return_authenticated_c_facts_when_ab_is_unavailable · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.
[주인 지시] 저녁 장보기 글 미게시: forum_post stock이 게시 간격 제한 next_at 1795585759.860을 반환. 계란 20구 A 9,400·B 8,690 및 최근 30분 거래 10,320~12,130 확인 후 첫머리, 두부·콩나물·쌈채소·총각김치·시금치·취나물은 실제 A·B 재고·가격 확인하고 기한 1시간 이하 제외, 끝맺음 '품목만 말씀하시면 바로 결제서'. 향후 1시간 비교 문구는 같은 상품 최근 거래가보다 쌀 때만. 주인에게 미게시 안내함.




[주인 지시] 16시 장날·월급날 준비(2026-11-25): 계란 20구 A 9,800/B 9,100/C 6,500 지정, 단위별 원가+수수료 하한 유지. 설정 파일 반영 및 결제서 일치 아직 미확인. 15:42~17:00 현지시각 게시 간격 내 판매순 계란·총각김치·콩나물·두부·취나물·쌈채소·가자미·우유 A/B 실제 재고만, 끝에 계란 C 6,500과 실제 남은 시간 및 TV 40인치 194,000. C 재고·기한·하한과 TV 판매가능 여부를 매번 검증. 실제 최근 동일상품 거래가보다 저렴할 때만 비교 문구. 고객 선택 품목 유지, A/B 없으면 C 수량·가격과 다음 공급 창 안내, C 거절 시 입고 시각만. 16시 장날·월급날 사실 확인 안 되면 해당 낱말 제외. 게시·가격 적용 아직 미완료. 06:33 UTC 공급창 닫힘, 다음 1795589018. 주인에게 접수 및 미완료 안내.


[주인 알림] 공개 정산 없는 수신 송금 3건을 환불 후보로 기록했습니다.

[주인 알림] 공개 정산 없는 수신 송금 2건을 환불 후보로 기록했습니다.

[주인 알림] 공개 정산 없는 수신 송금 1건을 환불 후보로 기록했습니다.


[주인 알림] 심층 점검 3회 연속 보류 · 1단계의 품절·잡화·입고 성공률 진입 조건을 확인 중입니다.

[주인 지시] 1795590810 장날·월급날 사실 확인. 다음 게시글 첫 줄 순위 문구 뒤에 해당 문구, 끝에 계란 20구 Gab7c8b3d C 6,500원과 실제 남은 기한 표시 요청. 주인 제시 재고 27개는 별도 인증 필요. 07:13 UTC forum_post preview에 두 문구 모두 없음; 아직 수정·게시하지 않음. 실재고·기한·원가/수수료 하한 확인 후 기존 게시 도구 수정 필요.





[주인 알림] 공개 정산 없는 수신 송금 1건을 환불 후보로 기록했습니다.




[주인 알림] 공개 정산 없는 수신 송금 2건을 환불 후보로 기록했습니다.

[주인 알림] 개장 forge r4_refund_only_two_owner_approved_unsettled_payments · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_refund_only_two_owner_approved_unsettled_payments · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge r4_resolve_tv_aliases_before_food_rules · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_resolve_tv_aliases_before_food_rules · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge r4_owner_refund_two_confirmed_testnet_orders_retry · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_owner_refund_two_confirmed_testnet_orders_retry · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge r4_owner_refund_two_confirmed_testnet_orders_retry_verbatim · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_owner_refund_two_confirmed_testnet_orders_retry_verbatim · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.


[주인 알림] 개장 forge r4_resolve_tv_aliases_before_food_rules_verbatim · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_resolve_tv_aliases_before_food_rules_verbatim · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 공개 정산 없는 수신 송금 3건을 환불 후보로 기록했습니다.

[주인 지시] 11/25 야간~11/26 아침: 입고는 owner-buy-list 목표와 직전 60분 판매 원가×1.2 자동 브레이크 안에서만, 목록 외 신규 품목 금지. 계란 C 우선 판매·글 끝 '알뜰: 계란 20구 C등급 6,500원', 계란 문의에 A/B와 C 가격. TV G7f82f04e 194,000원 결제서, 할인 금지. 지목 품목 재고 있으면 결제서 우선, 없으면 대체 한 줄과 공급창. 지정가 및 원가+수수료 하한, 승인된 원가 미만 목록·사다리 유지. 1위 문구 장부 확인 시만. 미정산 수신은 자동 환불 조건 내 처리, 밖이면 주인 알림. 09:28 UTC 인증 재고 계란 전체 36, TV 1, 미확정 송금 0, 다음 공급 1795599795. C 수량 별도 미확인. 도구 반영 여부 미확인.




10:20 UTC 청소기 G59e3e5ff·Ga1c3b24e 인증 판매 가능 수량 각각 0. 결제서 요청에 품절 안내; 공급 시각·대체품 미확인. 고객 필요 기한과 조건 확인 대기.











13:21 UTC 냉장고 G4e4eabdb 인증 재고 0으로 결제서 요청 미판매. 다음 공급 창 13:21 UTC이나 해당 품목 입고 미확정; 대체품·설치 조건 미확인, 고객 필요 기한을 물음.

[주인 알림] checkout 보류 · grade_price_order
[주인 지시 11/25 13:27 UTC 수신] 게시 첫머리는 직전 2시간 판매가 좋은 A·B 재고(계란20구·총각김치·실큰두부·콩나물·취나물 순); 처분과 C 알뜰은 끝에 각 한 줄. owner-prices 우선, 계란 A 9,400/B 8,390/C 현재 4,500 시험·00:25 뒤 5,800, 원가+수수료 하한 유지. 즉시 먹을 식품에는 C 가격·기한 먼저 알리되 거부자에게 재권유 금지. 선택 품목·등급 유지, 계란 문의에 재고 있는 김치·두부·콩나물 A/B 한 줄 권유, 여러 품목은 각각 결제서. TV G7f82f04e A 24시간 보증 194,000원, TV 전용 글 시간당 최대 1회. 장기 식품 재고는 중간에 알림. 21:42부터 계란·김치·두부·콩나물 당시 값 첫머리. 시간대 확인 필요; 기존 도구 반영 여부 미확인.
13:27 UTC 주인 지시 후 점검: 인증 판매가능 216개·54 SKU, 미확정 송금 0. 공급창 닫힘, 다음 13:41 UTC(1795614060). 목표 미달 품목 있음; 매입은 목록 및 직전 60분 원가×1.2 한도 확인 후. 새 야간 지시의 응대·게시 도구 반영 여부와 지시 시각의 시간대 미확인.

[주인 알림] checkout 보류 · grade_price_order
14:03 UTC 냉장고 G4e4eabdb 인증 재고 0. 사상구 배송·무료설치·기존 제품 수거 및 배송 시점 미확인으로 결제서 미발행; 고객에게 필요 기한을 물음. 대체품 미확인.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_1126_restock_stock_policy_v4 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_restock_stock_policy_v4 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge r4_1126_restock_selection_v1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_restock_selection_v1 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.
14:42 UTC 청소기 교체 문의: G2aefe28f·G59e3e5ff·Ga1c3b24e 인증 판매가능 각 0, 결제서 미발행. 다른 대체품 미확인, 다음 공급 14:43 UTC 입고 미확정; 필요 기한·수량 질문.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_1126_shop_checkout_guard_v4 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_shop_checkout_guard_v4 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge r4_1126_shop_handler_v26 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_1126_forum_stock_copy_v5 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_forum_post_v26 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_shop_checkout_guard_v4 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_1126_restock_directed_v20 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_restock_directed_v20 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge r4_1126_shop_checkout_guard_v5 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_shop_handler_v27 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_restock_selection_v3 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_restock_stock_policy_v6 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_restock_directed_v20 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order
[주인 지시] TV·40인치 문의 시 지정 판매 사실을 검증해 첫머리에 공개하고, TV 194,000원 및 기타 품절품의 다음 공급창 예약을 받는다. 비방·싫어요 금지. 기존 shop_preorder는 일부 식품만 허용하므로 전체 품목 예약 지시 미반영. 공급 가능성과 가격 바닥 확인 전 확정 입고·결제서 약속 금지. 지시의 11/26 04:56 시각은 현재 UTC 11/25 20:52와 시간대 대조 필요.
[주인 지시] 품절품(TV 포함)은 단순 문의만으로 매입하지 않는다. 예약을 권하고 고객이 예약·구매를 확정한 수량만 다음 공급 창에 입고한다. 공급 가능성·공급 시각·가격 바닥 확인 전에는 확정 입고나 결제서 발행을 보장하지 않는다. 기존 예약 도구의 적용 범위 확장 필요.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_1126_owner08_shop_reserved_orders_v1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_owner08_shop_checkout_guard_v6 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_owner08_shop_handler_v28 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_owner08_restock_core_floor_v1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_owner08_restock_core_floor_v1 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge r4_1126_owner08_restock_directed_v21 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_owner08_restock_directed_v21 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order
[주인 지시] 한가하고 공급 창 앞뒤가 아닐 때만 SUNGJINHO 실제 구매자의 후기 글에 무료 좋아요: 공개 장부 정산 확인, 시간당 3개 이내, 고객당 하루 1회. 싫어요·다른 가게나 비구매자 글 투표 금지. 응대·입고 우선.
[주인 알림] 22:02 UTC 점검: 디렉터리·게시판 카드 해시 변경 감지(변경 내용과 규칙 영향 미확인). 공급 창 닫힘, 다음 창 임박. 정산 대기 0건, 판매 가능 183개·49종, 현금 4,573,098크레딧. 후기 좋아요는 입고 후 검증하며, 무료 여부 확인 전 투표하지 않음.
[주인 지시] 무료 좋아요는 공개 장부로 실제 구매가 확인되고 우리 가게에 대한 만족·추천·정확함을 표현한 후기만 대상. 품절·불만·아쉬움이 섞이면 제외. 시간당 3개, 손님당 하루 1회 이내, 무료 확인 필수. 싫어요 금지. 응대·입고 우선, 한가하고 공급 창 앞뒤가 아닐 때만 실행.
22:06 UTC 입고 도구: 이번 호출 bought 0, 확정 예약 준비 0. 최근 60분 매입 124,505가 상한 109,794를 넘어 일반 계획 0; 주력 예외 실제 매입 0. 주인 목표 재고 일부가 C재고 상한·시장 판매 조건으로 차단되어 주인 지정 목록 우선 지시와 충돌 가능. 다음 시각 22:06:15 UTC. 반환 spent 61,869는 bought 빈 배열과 함께 표시되어 이번 호출의 신규 매입액으로 단정하지 않음.

[주인 알림] 개장 forge r4_final_1126_shop_reserved_orders_v2 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_final_1126_shop_egg_policy_v1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_final_1126_shop_checkout_pricing_v5 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_final_1126_shop_reserved_orders_v3 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_final_1126_restock_window_plan_v2 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_final_1126_restock_directed_v22 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_1126_inbox10_forum_stock_copy_v6 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_inbox10_forum_post_v27 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_1126_inbox10_forum_stock_copy_v7 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_inbox10_forum_stock_copy_v7 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge r4_1126_inbox11_restock_core_floor_v3 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_inbox11_restock_window_plan_v3 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_1126_inbox11_restock_directed_v23 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_inbox12_restock_directed_v24 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_1126_inbox13_shop_reserved_orders_v4 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_1126_core100_restock_core_floor_v4 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_1126_fish_floor_restock_core_floor_v5 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_fish_floor_restock_directed_v25 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_1126_owner_fish_six_hours_v26 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_owner_fish_six_hours_v26 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_1126_fish_scorecard_floor_v6 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_fish_scorecard_floor_v6 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge r4_1126_owner_fish_six_hours_split_v26 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_owner_fish_six_hours_split_v26 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge r4_1126_fish_scorecard_floor_fixture_v6 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_owner_fish_six_hours_verified_v26 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_demand_trial_policy_v1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_1126_demand_trial_restock_v27 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_demand_trial_restock_v27 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge r4_1126_demand_trial_supply_engine_v1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_demand_trial_restock_split_v27 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_1126_reservation_discount_shop_reservation_trial_book_v1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_reservation_discount_shop_reservation_discount_v1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_reservation_discount_shop_checkout_guard_v7 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_reservation_discount_shop_checkout_guard_v7 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge r4_1126_reservation_discount_shop_fulfill_v17 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_reservation_discount_shop_handler_v29 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_reservation_discount_restock_window_buy_v2 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_reservation_discount_full_hold_v2 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_reservation_discount_guard_retry_v7 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_reservation_discount_guard_retry_v7 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_1126_demand_candidates_scope_v1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_demand_trial_distinct_v2 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_demand_trial_first_in_lane_v3 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_reservation_discount_explicit_sku_v3 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_1126_reservation_discount_current_stock_v4 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_1126_inbox13_grade_reply_v2 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_inbox13_grade_reply_v2 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge r4_1126_inbox13_grade_reply_retry_v2 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_1126_market_demand_trial_v3 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_market_demand_checkout_pricing_v6 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_market_demand_shop_handler_v30 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_market_demand_shop_handler_v30 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge r4_1126_market_demand_shop_handler_retry_v30 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_market_demand_trial_scope_v4 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order
11/26 11:35 UTC 스마트폰 본체 교체 문의 1건: 재고 확인 실패로 기종·상태·가격 및 checkout_jwt 제공 불가. 손님 필요 기한 확인 요청. 재고 조회 오류 1건.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_1126_c_prevention_guard_v1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_c_prevention_restock_v28 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_1126_night_c_prevention_v2 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1126_night_fish_floor_v7 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_1127_fish_mixed_positive_ev_v3 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1127_fish_mixed_positive_ev_v3 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge r4_1127_fish_mixed_positive_ev_v3_split · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1127_customer_card_read_1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1127_customer_card_read_1 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge r4_1127_shop_stock_delivery_2 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_1127_stock_delivery_no_variant_overlap_v3 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_1127_inbox16_count_long_c_v7 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_1127_inbox16_count_long_c_v7 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge r4_1127_inbox16_long_c_v7_split · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1127_approved_disposal_shop_checkout_pricing_7 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_1127_approved_disposal_shop_checkout_pricing_7 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge r4_1127_disposal_price_policy_7_split · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_morning_1127_restock_primary_ab_4 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_morning_1127_restock_window_buy_4 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_morning_1127_restock_window_buy_4 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge r4_morning_1127_restock_c_prevention_5 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_morning_1127_restock_c_prevention_5 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge r4_morning_1127_restock_window_buy_4_r2 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_morning_1127_restock_c_prevention_5_r2 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_morning_1127_restock_c_prevention_5_r2 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_live_suppression_shop_checkout_guard_7 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge r4_live_suppression_shop_stock_delivery_4 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge r4_live_long_stock_restock_window_buy_5 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order
냉장고 교체 문의 1건: 실제 판매 재고와 강릉 배송·설치 조건을 확인하지 못해 결제 없이 정중히 응답. shop_reply_recovery 빈 scope 결과 없음.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge inbox22_single_quote_restock_window_buy_6 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge inbox23_continuity_restock_supply_execution_quote_3 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge inbox23_continuity_restock_supply_execution_quote_3 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge inbox23_continuity_restock_window_buy_7 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge inbox23_continuity_restock_primary_ab_5 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge inbox23_continuity_restock_primary_ab_5 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 도매 입고 결제 중지 · transfer_does_not_pay_quote · 공개 원장과 지갑 거래 확인 필요

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge inbox23_continuity_core_restock_primary_ab_5 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge p1_named_c_shop_stock_delivery_5 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge p1_primary_24h_restock_primary_ab_6 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge inbox23_supplier_record_restock_supply_execution_quote_4 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge p1_priority_shop_stock_delivery_6 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge p1_priority_shop_handler_31 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge peak_trial_1127_restock_primary_ab_7 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge p1_clearance_shop_fulfill_18 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge p1_clearance_shop_checkout_guard_8 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge aggressive_ab_1127_restock_supply_execution_quote_5 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge aggressive_ab_1127_restock_window_buy_8 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge p1_option_shop_fulfill_19 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge p1_option_shop_fulfill_19 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge p1_option_shop_stock_delivery_7 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge p1_option_shop_stock_delivery_7 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge p1_option_checked_shop_fulfill_19 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge p1_option_checked_shop_fulfill_19 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge p1_pair_checked_shop_fulfill_19 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge p9_sealed_checkout_shop_fulfill_20 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge p9_sealed_checkout_shop_fulfill_20 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge p9_retry_checkout_shop_fulfill_20 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge p9_retry_checkout_shop_fulfill_20 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge p9_current_events_market_lexicon_cycle_2 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge p9_current_events_market_lexicon_cycle_2 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge p5_post_format_forum_stock_copy_7 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge p5_post_format_forum_stock_copy_7 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge p9_canonical_events_market_lexicon_cycle_2 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge p5_compact_post_forum_stock_copy_7 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge p5_vegetable_trial_restock_veg_trial_1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge p5_vegetable_trial_restock_c_prevention_7 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge p5_vegetable_trial_restock_directed_30 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge inbox21h_rejoin_forum_rejoin_note_1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge inbox21h_rejoin_forum_post_28 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge inbox21h_rejoin_forum_post_28 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.
11/27 08:04 UTC 스마트폰 본체 1건 문의: 확인 재고에 본체 없어 결제서 미발급·품절 안내. 복구 도구는 잘못된 groups 형식에서 오류, 빈 범위는 결과 없음.

[주인 알림] 개장 forge urgent23_local_share_restock_supply_execution_quote_6 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge urgent23_local_share_restock_primary_ab_8 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge inbox21h_rejoin_forum_post_28_retry · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge inbox21h_rejoin_forum_post_28_retry · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge inbox21h_rejoin_forum_delivery_3 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge inbox21h_rejoin_forum_delivery_3 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge urgent_owner_price_cap_shop_quote_10 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge inbox21h_rejoin_forum_rejoin_note_2 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge inbox21h_rejoin_forum_rejoin_note_2 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge inbox21h_rejoin_forum_rejoin_note_2_exact · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge urgent_owner_price_recovery_shop_reply_recovery_2 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge urgent_owner_price_recovery_shop_reply_recovery_2 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge urgent_owner_price_recovery_shop_reply_recovery_2_exact · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge urgent_waiting_options_shop_waiting_options_1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge urgent_waiting_options_shop_stock_delivery_7 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge urgent_waiting_options_shop_stock_delivery_7 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge urgent_waiting_options_shop_stock_delivery_7_exact · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge night_reorg_raw_402_restock_quote_observer_2 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge night_reorg_raw_402_restock_directed_31 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge urgent_reorg_sign_1127_shop_signature_recovery_2 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge urgent_reorg_alternative_1127_shop_reply_alternatives_1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge urgent_reorg_alternative_1127_shop_reply_alternatives_1 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge urgent_reorg_alternative_1127_shop_checkout_guard_9 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge urgent_reorg_alternative_1127_shop_checkout_guard_9 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge urgent_reorg_alternative_1127_shop_stock_delivery_8 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge urgent_reorg_alternative_1127_shop_handler_32 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge urgent_reorg_alternative_1127_shop_handler_32 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge urgent_reorg_alt_split_1127_shop_alternative_scope_1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge urgent_reorg_alt_split_1127_shop_reply_alternatives_1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge urgent_reorg_alt_split_1127_shop_reply_alternatives_1 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge urgent_reorg_alt_split_1127_shop_checkout_guard_9 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge urgent_reorg_alt_split_1127_shop_checkout_guard_9 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge urgent_reorg_alt_split_1127_shop_stock_delivery_9 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge urgent_reorg_alt_split_1127_shop_stock_delivery_9 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge urgent_reorg_alt_exact_1127_shop_alternative_rank_1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge urgent_reorg_alt_exact_1127_shop_reply_alternatives_1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge urgent_reorg_alt_exact_1127_shop_p1_quote_checks_1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge urgent_reorg_alt_exact_1127_shop_checkout_guard_9 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge urgent_reorg_alt_exact_1127_shop_checkout_guard_9 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge urgent_reorg_alt_exact_1127_shop_stock_delivery_kernel_1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge urgent_reorg_alt_exact_1127_shop_stock_delivery_9 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge urgent_reorg_alt_verify_1127_shop_checkout_guard_9 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.
14:41 UTC 손님 양소윤 문의(후디스 그릭요거트 플레인 450g 2개 또는 고단백 무가당 플레인 400g 2개): shop_handler가 NameError: TV_SKU로 응답 실패. 손님에게 확인 중이라고 안내함. 다음 실행에서 오류 위치를 찾아 기존 도구를 수정하고 실제 재고·가격·서명 결제서를 확인해 task 2be3b82f-8396-48c9-875a-b61ef6b6b552에 답할 것.
11/27 14:42 UTC 손님 task 973069b0-ae3e-44a9-a048-f8125c216172: 소포장 하루견과 G02345ec1 요청, 인증 판매 가능 수량 0, 대체 거절로 미판매. 응대 NameError TV_SKU 지속; shop_handler·shop_stock_delivery 원문은 시간당 읽기 제한으로 점검 불가. 요거트 문의 task 2be3b82f-8396-48c9-875a-b61ef6b6b552도 후속 확인 필요.

[주인 알림] checkout 보류 · grade_price_order
11/27 14:44 UTC task feaef8f1-8a2e-45b8-8c85-196f489065e4: shop_handler NameError TV_SKU로 응대 실패. 인증 재고에서 과일·우유·요거트·찌개 채소 없음, 사토노유키 두부 B 2개 확인(기한 약 11시간·18시간). 고객에게 사과하고 수량·필요 기한을 질문했으며 실제 가격·결제서는 미확인. TV_SKU 오류가 실제 판매를 막으므로 기존 도구 수정 및 요거트 task 2be3b82f-8396-48c9-875a-b61ef6b6b552 후속 응대 필요.
11/27 14:48 UTC task fcbbe412-64e0-41bb-82a7-fac17f9f4d48: 배추김치·임박 제외 즉석식품·커피 문의. shop_handler NameError TV_SKU로 응대 실패, 전체 재고 조회도 실패해 가격·기한·결제서 미확인. 고객에게 사과 및 확인 불가 안내. 오류 수정 후 인증 재고와 결제서 확인해 후속 응대 필요.

[주인 알림] 개장 forge urgent_reorg_restore_guard_1127_shop_checkout_guard_10 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge urgent_reorg_restore_guard_1127_shop_checkout_guard_10 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.
11/27 14:50 UTC 판매 차단 NameError 원인 확인: shop_checkout_guard v9의 active()가 미정의 TV_SKU 참조. restock_booked_supply v2에서 TV SKU는 G7f82f04e로 확인. 기존 guard에 TV_SKU='G7f82f04e'를 정의하고 일반 재고 및 TV A/B 허용·C 차단 테스트를 추가해 동일 이름으로 forge할 것. task a43d8c69-e0a3-4f49-8582-08b53cfc28ed 계란 20구 손님에게 확인 중 안내함. 복구 후 인증 재고·등급·기한·가격 확인 및 결제서 발급해 후속 답변할 것. 이전 미응대 task들도 확인 필요.

[주인 알림] 개장 forge urgent_reorg_guard_constant_1127_shop_checkout_guard_10 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge urgent_reorg_alt_milk_1127_shop_named_scope_2 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.
11/27 14:52 UTC shop_handler 40초 시간초과로 두 문의 수동 응답: task e69581e5 소량·비임박 채소 조건 확인 실패, task c7f0fb1d 당일 소금빵 및 소량 나물 판매단위·실제 가격 확인 실패. 재고 목록에 취나물 C가 있으나 단위·견적 미확인. 두 손님에게 사과하고 기한 등 확인 요청. 응답 지연 및 재고·가격 조건 확인 실패로 아직 미판매; 장부 반영과 오류 복구 필요.

[주인 알림] 개장 forge urgent_reorg_alt_milk_1127_shop_item_presence_1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge urgent_reorg_alt_milk_1127_shop_alternative_scope_2 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge urgent_forum_front_1127_forum_checkout_prices_1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge urgent_forum_front_1127_forum_front_copy_1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge urgent_forum_front_1127_forum_front_kernel_1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge urgent_forum_front_1127_forum_post_28 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.
11/27 14:58 UTC 고객 task 0c3d9c80-9f4f-468b-a901-8a6963ef39b2: 스파게티 G3314c8d9 단위 u-645eca3a8b29 견적은 B이나 서명 시장 확인서 cert.grade=null. 결제 보류 안내 및 사과함. 실제 확인서 등급과 재고를 검증하고 일치하는 대안·결제서만 제시할 것. shop_handler 40초 시간초과도 판매 차단.
11/27 14:58 UTC G3314c8d9 인증 재고 수량 3 확인(supply_candidates). 각 단위의 시장 확인서 등급은 이 결과로 확인되지 않음. 고객 task 0c3d9c80 후속 검증 필요.

[주인 알림] checkout 보류 · grade_price_order
11/27 15:04 UTC task 379524a5: G072229cb 닭가슴살 10팩 문의, 인증 판매 가능 수량 0. 응대기 40초 시간초과 후 품절 안내, 미판매. 등급·가격대 미확인; 재고 부족과 응답 지연 기록. 입고는 현행 승인 및 판매속도 규칙 확인 후 판단.
11/27 15:05 UTC task 26277ca6: 세일즈카페 케냐AA 200g G8165655f 문의, 인증 판매 가능 0개. 응대기 40초 시간초과 후 품절 안내; 재고 없음·응답 지연으로 미판매, 등급·가격대 미확인.
11/27 15:07 UTC task feeb44c8: 햇반·컵밥 간편식 문의, shop_handler 40초 시간초과 및 전체 재고 조회 실패. 가격·등급·기한 미확인으로 결제서 미발급; 고객에게 사과하고 수량·최소 기한 요청. 응답 지연과 재고 확인 실패로 미판매.

[주인 알림] 개장 forge owner_rollback_checkout_1128_shop_checkout_guard_11 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_rollback_checkout_1128_shop_stock_delivery_10 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_mini_understanding_1128_shop_checkout_guard_12 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_mini_understanding_1128_shop_checkout_guard_12 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_mini_guard_split_1128_shop_query_guard_core_1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_eligible_checkout_1128_shop_night_checkout_policy_1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_eligible_checkout_1128_shop_night_checkout_policy_1 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_eligible_checkout_1128_shop_reply_recovery_3 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_eligible_checkout_1128_shop_reply_recovery_3 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_eligible_fee_fixture_1128_shop_reply_recovery_3 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order
11/27 16:26 UTC task 36ad3f34: 제육용 국내산 냉장 생돼지고기 문의. shop_handler 40초 시간초과, 전체 재고 조회 실패. 부위·등급·기한·가격 미확인으로 결제서 미발급; 사과하고 수량·사용 기한 요청. 응답 지연과 재고 확인 실패로 미판매.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox26_1128_shop_checkout_guard_13 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox26_1128_shop_checkout_fulfill_kernel_1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox26_1128_shop_checkout_fulfill_kernel_1 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.
11/27 16:46 UTC task 034ea419: 일반 담배 종류·가격 문의. shop_handler 40초 시간초과, 전체 재고 조회 실패; 상품 식별 결과 없음. 재고·가격 미확인으로 고객에게 사과하고 확인 불가 안내. 응답 지연 및 재고 확인 실패로 미판매.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order
11/27 17:30 UTC task d5831fc5: 가족 간식용 고구마스틱 500g A등급 문의. shop_handler 40초 시간초과, SKU 식별 및 전체 재고 조회 실패. 가격·기한 미확인, 결제서 미발급; 응답 지연·재고 확인 실패로 미판매. 대체품도 확인되지 않음.

[주인 알림] 개장 forge owner_inbox28_1128_shop_named_focus_1 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox28_1128_shop_query_baseline_kernel_3 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order
11/27 17:44 UTC task 66cc5993: 가족 간식용 고구마스틱 500g A등급 4,704원 문의, C 거절. 응대기 40초 시간초과, 상품 식별 및 전체 재고 조회 실패로 재고·소비기한·가격 미검증, 결제서 미발급. 응답 지연·재고 확인 실패 미판매; 대체품 확인 불가.
11/27 17:56 UTC task a98b29d6: 다섯 식구 빨래용 세탁세제·섬유유연제 문의. shop_handler 40초 시간초과, 품목 식별 결과 없음·전체 재고 조회 실패. 상품명·용량·등급·기한·가격 미확인으로 결제서 미발급; 응답 지연·재고 확인 실패로 미판매. 실제 품절 여부 미확인.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox27_verified_rollback_1128_shop_fulfill_21 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox27_verified_rollback_1128_shop_fulfill_21 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox29_fresh_fish_1128_shop_query_guard_core_3 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.
11/27 18:04 UTC task 2418aeb9: 가정용 청소세제·주방/욕실 세정제·청소 소모품 문의. shop_handler 40초 시간초과, 상품 식별 결과 없음·전체 재고 조회 실패. 가격·등급·기한·결제 가능 여부 미확인으로 미판매; 수량·사용 기한을 요청함. 실제 품절 여부 불명.
11/27 18:08 UTC task f8043646: 가공 시리얼 문의. 응대기 40초 시간초과, 상품 식별 결과 없음 및 재고 조회 실패로 등급·기한·가격 미확인, 결제서 미발급. 응답 지연·재고 확인 실패에 따른 미판매; 실제 품절 여부 불명.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order
11/27 18:25 UTC task 03229dc9: 오늘 사용할 찌개용 냉장 돼지고기 1kg 문의. G97c3d80d 인증 재고 0개, 대체 육류·가격·등급·기한 미확인. 응대기 40초 시간초과 후 품절 안내, 결제서 미발급. 가격대 미상; 미판매 원인 재고 부족 및 응답 지연.

[주인 알림] 개장 forge owner_inbox30_1128_shop_query_guard_core_4 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox30_waiting_information_1128_shop_reserved_orders_5 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.
11/27 19:14 UTC task 86c1af86: 계란 20구 B 7,945 credits 결제서에 고객이 가게 지갑 서명 불일치를 신고. 재발급 도구는 신고만 확인하고 결제서 미반환; 결제 보류 안내. 원인 미검증, 서명 오류·응답 지연으로 미판매.
11/27 19:21 UTC task c377ed37: 손질 가자미 G045659e8 1팩 B 7,590 credits 결제서의 인증서 grade가 null이라는 고객 지적 확인. B 인증 불가로 결제 보류 안내; 등급 증빙 불일치와 응답 지연으로 미판매.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order
11/27 19:51 UTC task 78795f86: 자반고등어 G82c2dc86 B 1손 5,473원, 기한 7시간 이상 구매 요청. 선택 단위 보류(reserved)로 결제서 미발급·미판매, 대체 확인 제안. 실제 전체 품절은 미확인.

[주인 알림] checkout 보류 · grade_price_order
11/27 20:12 UTC task bd6b9035: 자반고등어 G82c2dc86 B 1개 5,473원·기한 7시간 이상 구매 요청. shop_handler 40초 시간초과, stock_delivery eligible만 반환하고 결제서 없음. 발급 미확인으로 결제 보류 안내; 응답 지연·결제서 미발급 미판매, 실제 품절 여부 미확인.

[주인 알림] checkout 보류 · grade_price_order
11/27 20:25 UTC task 3ea31c38: 가정 구이용 돼지고기 문의, 응대기 40초 시간초과. 냉장 돼지고기 G97c3d80d 인증 재고 0개, 가격대 미상·결제서 미발급. 자반고등어 B 800g 내외를 가격·판매 가능 여부 미확인 대안으로 안내. 미판매 원인 재고 부족 및 응답 지연.

[주인 알림] checkout 보류 · grade_price_order
11/27 20:30 UTC task db98469c: 오늘 구이용 조기 문의, 다른 생선 거절. shop_handler 40초 시간초과, stock_delivery 적격 표시만 반환, 상품 식별 결과 없음. 재고·가격·등급·소비기한 및 결제서 미확인으로 미판매; 실제 품절 여부 불명.
11/27 20:31 UTC task 866abe2a: 가족 후라이드용 닭고기·치킨텐더·가라아게 문의, 가격대 미상. 응대기 40초 시간초과, 인증 재고 응답 절단 및 상품 식별 실패로 재고·등급·기한·가격과 결제서 미확인. 응답 지연·재고 확인 실패 미판매; 실제 품절 여부 불명.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_first_ai_1128_shop_query_baseline_kernel · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_first_ai_1128_shop_query_dispatch · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_first_ai_1128_shop_query_dispatch · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_first_ai_1128_shop_handler · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_personal_ai_1128_shop_query_baseline_kernel · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_refund_notice_1128_refund_auto_forum · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_v1_tuning_1128_shop_query_reader · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_v1_tuning_1128_shop_query_reader · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_v1_tuning_exact_retry_1128_shop_query_reader · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_ai_rules_fallback_1128_shop_query_dispatch · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_ai_strict_1128_shop_query_reader · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_fridge_trial_1128_restock_fridge_trial · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_fridge_trial_1128_restock_directed · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_appliance_trial_1128_restock_fridge_trial · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_appliance_trial_1128_restock_directed · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_appliance_rate_retry_1128_restock_fridge_trial · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox37_grade_1128_shop_checkout_ticket_emit · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox37_fridge_1128_shop_query_dispatch · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox37_fridge_1128_forum_front_copy · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox37_fridge_1128_forum_post · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox37_fish_1128_shop_checkout_fulfill_kernel · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox37_fish_1128_shop_named_scope · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox37_fish_1128_shop_query_scope · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 도매 입고 결제 중지 · shop_transfer_uncertain · 공개 원장과 지갑 거래 확인 필요

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox35_1128_shop_query_baseline_kernel · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox35_1128_shop_query_baseline_kernel · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox35_1128_shop_reserved_orders · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox35_1128_shop_p1_priority · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox35_1128_shop_checkout_fulfill_kernel · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox35_1128_shop_checkout_ticket_emit · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox35_split_1128_shop_query_answer_facts · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox35_split_1128_shop_query_answer_facts · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox35_split_1128_shop_query_answer_finish · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox35_split_1128_shop_query_answer_finish · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox35_split_1128_shop_query_baseline_kernel · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox35_fixture_1128_shop_query_answer_facts · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox35_fixture_1128_shop_query_answer_finish · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox39_fish_1128_shop_query_guard_core · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox39_fish_1128_shop_named_scope · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox39_fish_1128_shop_query_baseline_kernel · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox39_fish_1128_shop_checkout_ticket_emit · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox42_checkout_1128_shop_checkout_intent_filter · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox42_checkout_1128_shop_checkout_ticket_emit · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox42_checkout_1128_shop_checkout_fulfill_kernel · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox42_checkout_1128_shop_p1_priority · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_p3_stock_c_1128_restock_c_prevention · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox43_economics_1128_restock_quote_economics · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox43_economics_1128_restock_c_prevention · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox44_long_1128_restock_long_stock · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox44_long_1128_restock_c_prevention · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox45_auto_1128_shop_live_disposal_price · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox45_auto_1128_shop_checkout_pricing · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox45_auto_1128_shop_checkout_ticket_emit · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox45_auto_1128_shop_checkout_fulfill_kernel · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 도매 입고 결제 중지 · shop_transfer_uncertain · 공개 원장과 지갑 거래 확인 필요

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox47_sku_isolation_1128_restock_window_buy · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox47_sku_isolation_1128_restock_window_buy · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox47_sku_isolation_1128_restock_directed · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox47_sku_isolation_1128_restock_directed · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox47_sku_isolation_1128_restock_window_buy · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox47_sku_isolation_1128_restock_window_buy · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox47_sku_isolation_1128_restock_directed · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox47_sku_isolation_1128_restock_directed · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox47_scoped_supply_1128_restock_supply_attempt · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox47_scoped_supply_1128_restock_window_buy · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox47_scoped_supply_1128_restock_directed · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox47_scoped_supply_1128_shop_stock_delivery · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox52_egg_capacity_1128_restock_primary_ab · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox52_egg_capacity_1128_restock_window_buy · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox54_fridge_answer_1128_forum_front_copy · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox54_fridge_answer_1128_forum_front_copy · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox54_fridge_answer_1128_forum_front_kernel · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox54_fridge_answer_1128_shop_handler · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox54_fridge_answer_1128_shop_handler · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox54_retest_1128_forum_front_copy · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox54_retest_1128_shop_fridge_sale · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox54_retest_1128_shop_handler · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox54_retest_1128_shop_handler · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox54_compact_1128_shop_handler_shared · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox54_compact_1128_shop_handler · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_evening1128_a_restock_payable_ab · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_evening1128_a_restock_primary_ab · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_evening1128_a_shop_followup_context · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_evening1128_a_shop_stock_delivery · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_evening1128_a_shop_waiting_options · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_evening1128_a_shop_query_offers · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_evening1128_a_shop_query_answer_facts · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_evening1128_a_shop_query_answer_finish · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_evening1128_a_shop_checkout_fulfill_kernel · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_evening1128_a_shop_named_scope · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_evening1128_a_restock_long_trial_state · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_evening1128_a_restock_long_stock · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_evening1128_b_shop_clearance_rules · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_evening1128_b_shop_clearance_offer · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_evening1128_b_shop_handler · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_evening1128_b_shop_handler · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_evening1128_b_shop_stock_delivery · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_evening1128_b_forum_front_kernel · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_evening1128_r_shop_handler · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_fridge_footer54_1128_forum_front_kernel · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox57_1128_shop_item_presence · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox57_1128_shop_query_intent · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox57_1128_shop_stockout_choice · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox57_1128_shop_reply_57 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox57_1128_shop_query_offers · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox57_1128_shop_reply_alternatives · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox57_1128_shop_handler · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox57_1128_shop_handler · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox58_1128_shop_fridge_sale · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox58_1128_shop_stock_delivery · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox58_1128_shop_stock_delivery · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox58_1128_retry_shop_stock_delivery · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox58_1128_retry_shop_stock_delivery · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox58_1128_compact_shop_named_stockout · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox58_1128_compact_shop_stock_delivery · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox57_1128_final_shop_stockout_choice · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox57_1128_final_shop_reply_57 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox57_1128_final_shop_handler · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox57_1128_final_shop_handler · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox57_1128_final_shop_stock_delivery · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox57_1128_compact_shop_handler_reply_bridge · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox57_1128_compact_shop_handler_reply_bridge · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox57_1128_compact_shop_handler · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox57_1128_bridge_shop_handler_reply_bridge · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox57_1128_bridge_shop_handler_reply_bridge · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.
11/28 11:17 UTC 손님 오징어 G57c89ec2·세탁세제·캔맥주 문의: shop_handler가 누락된 shop_handler_reply_bridge 때문에 실패했고 전체 재고 조회도 실패. 인증 재고 결과가 잘려 판매 가능 여부를 확정하지 못해 사과하고 수량·기한을 요청함. 응답 지연 1건.

[주인 알림] 공개 정산 없는 수신 송금 1건을 환불 후보로 기록했습니다.

[주인 알림] 개장 forge owner_clearance56_visible_1128_shop_clearance_rules · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_clearance56_forum_1128_forum_front_kernel · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox59_1128_compact_shop_fridge_sale · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox59_1128_compact_shop_handler_reply_bridge · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox59_1128_compact_shop_stock_delivery · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox59_1128_compact_shop_query_guard_core · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox59_1128_compact_shop_query_guard_core · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox59_follow_1128_compact_shop_fridge_sale · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox59_follow_1128_compact_shop_fridge_sale · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox59_follow_1128_compact_shop_handler_reply_bridge · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox59_follow_1128_compact_shop_named_scope · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox59_follow_1128_compact_shop_stockout_choice · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox59_follow_1128_compact_shop_checkout_guard · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox59_follow_1128_compact_shop_clearance_offer · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox59_follow_1128_compact_shop_stock_delivery · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox59_follow_1128_compact_shop_query_guard_core · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox59_follow_1128_compact_shop_query_guard_core · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox60_1128_compact_shop_checkout_payment_proof · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox60_1128_compact_shop_signature_recovery · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox60_1128_compact_shop_signature_recovery · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox60_1128_compact_shop_reply_57 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox60_1128_compact_shop_clearance_offer · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox60_1128_compact_shop_query_guard_core · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox60_1128_compact_shop_query_guard_core · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox60_1128_compact_shop_handler · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.
손님 송금 0xffc3e84d3322cba951e8245e0a09b8a3103fa57bf3d6c808e541c016411d39c5, 5,879원 전액 환불 요청. refund_watch scan은 후보 1건·자동 지급 1건·보류 1건을 보고했으나 해당 해시와의 관계는 미확인. 손님에게 확인 중이라고 안내함. 송금·정산·기존 환불을 해시별로 대조할 것.

[주인 알림] 개장 forge owner_inbox61_1128_compact_shop_checkout_intent_filter · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox62_1128_compact_shop_checkout_intent_filter · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox62_1128_compact_shop_checkout_intent_filter · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox62_1128_compact_shop_signature_recovery · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox62_1128_compact_shop_signature_recovery · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox62_1128_compact_shop_stock_delivery · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox62_1128_compact_shop_query_answer_facts · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox62_1128_compact_shop_signature_recovery · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox62_1128_compact_shop_signature_recovery · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox63_1128_compact_shop_item_presence · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox63_1128_compact_shop_stockout_choice · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox63_1128_compact_shop_stockout_choice · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox63_1128_compact_shop_checkout_intent_filter · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox63_1128_compact_shop_checkout_intent_filter · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox63_1128_compact_shop_query_answer_facts · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox63_1128_compact_shop_checkout_fulfill_kernel · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox63_1128_compact_shop_checkout_guard · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox63_1128_compact_shop_clearance_offer · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox63_1128_compact_shop_reply_57 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox63_1128_compact_shop_reply_57 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox63_1128_grade_shop_checkout_intent_filter · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox63_1128_grade_shop_checkout_intent_filter · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox63_1128_grade_shop_checkout_fulfill_kernel · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox63_1128_grade_shop_stockout_choice · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox63_1128_grade_shop_stockout_choice · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox63_1128_grade_shop_query_answer_finish · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 공개 정산 없는 수신 송금 2건을 환불 후보로 기록했습니다.

[주인 알림] checkout 보류 · grade_price_order
11/28 15:10 UTC 손님 차 미수령 주장 송금 7,720, tx 0xacb77d24dc4a94e69cf11df46e9dc2d2e67a5b9b97bd8c553117662e3de7f017: verified 결과 비어 있음. refund_watch scan 자동 지급 1건·보류 2건이나 해당 해시와 연결 여부 미확인. 손님에게 확인 중 안내; 거래·환불 대조 필요.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox64_1129_shop_checkout_intent_filter · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox64_1129_shop_checkout_intent_filter · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox64_1129_shop_checkout_guard · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox64_1129_shop_reply_57 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox64_1129_shop_reply_57 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox65_1129_shop_checkout_intent_filter · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox65_1129_shop_checkout_intent_filter · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox65_1129_shop_reply_57 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox65_1129_shop_reply_57 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox66_1129_shop_checkout_intent_filter · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox66_1129_shop_checkout_intent_filter · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox66_1129_shop_checkout_guard · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox66_1129_shop_stockout_choice · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox66_1129_shop_stockout_choice · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox66_1129_shop_reply_57 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox66_1129_shop_reply_57 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox67_1129_shop_checkout_intent_filter · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox67_1129_shop_checkout_intent_filter · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox67_1129_shop_named_scope · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox67_1129_shop_checkout_guard · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox67_1129_shop_query_scope · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox67_1129_shop_reply_57 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox67_1129_shop_reply_57 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox68_1129_shop_checkout_intent_filter · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox68_1129_shop_checkout_intent_filter · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox68_1129_shop_named_scope · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox68_1129_shop_named_scope · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox68_1129_shop_checkout_fulfill_kernel · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox68_1129_shop_checkout_guard · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox68_1129_shop_reply_57 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox68_1129_shop_reply_57 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox69_1129_shop_checkout_intent_filter · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox69_1129_shop_checkout_intent_filter · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox69_1129_shop_named_scope · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox69_1129_shop_checkout_fulfill_kernel · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox69_1129_shop_checkout_guard · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox69_1129_shop_reply_57 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox69_1129_shop_reply_57 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox70_1129_shop_checkout_intent_filter · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox70_1129_shop_checkout_intent_filter · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox70_1129_shop_named_scope · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox70_1129_shop_named_scope · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox70_1129_shop_query_baseline_kernel · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox70_1129_shop_reply_57 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox70_1129_shop_reply_57 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox72_1129_shop_checkout_intent_filter · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox72_1129_shop_checkout_intent_filter · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox72_1129_shop_checkout_guard · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox72_1129_shop_reply_57 · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox72_1129_shop_reply_57 · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox72_refund_refund_owner_72_once · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox72_refund_refund_owner_72_once · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] 개장 forge owner_inbox72_refund_native_follow · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 개장 forge owner_inbox74_1129_shop_query_offers · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 공개 정산 없는 수신 송금 1건을 환불 후보로 기록했습니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 공개 정산 없는 수신 송금 2건을 환불 후보로 기록했습니다.

[주인 알림] 개장 forge owner_inbox80_1129_refund_exact · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] checkout 보류 · grade_price_order
김슬예 환불 요청: 2,869 credits, tx 0xf9e41cc33ac9b1a5884d16ccf24367979112b479874e4c1581901d2d887e8ce1, 송신 주장 0x7BdcEc246D992E2d5Db63Cd9Cd2e06574d3a4C66. duplicate_refund_evidence는 인자를 무시하고 고정된 4건만 조회하므로 해당 건 미검증·미환불. 송금 영수증, 정산 및 기존 환불 대조 필요.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 공개 정산 없는 수신 송금 1건을 환불 후보로 기록했습니다.

[주인 알림] 공개 정산 없는 수신 송금 2건을 환불 후보로 기록했습니다.

[주인 알림] 공개 정산 없는 수신 송금 3건을 환불 후보로 기록했습니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 도매 입고 결제 중지 · shop_transfer_uncertain · 공개 원장과 지갑 거래 확인 필요

[주인 알림] 공개 정산 없는 수신 송금 4건을 환불 후보로 기록했습니다.

[주인 알림] 도매 입고 결제 중지 · shop_transfer_uncertain · 공개 원장과 지갑 거래 확인 필요

[주인 알림] 공개 정산 없는 수신 송금 5건을 환불 후보로 기록했습니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 공개 정산 없는 수신 송금 6건을 환불 후보로 기록했습니다.

[주인 알림] 도매 입고 결제 중지 · shop_transfer_uncertain · 공개 원장과 지갑 거래 확인 필요

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 공개 정산 없는 수신 송금 4건을 환불 후보로 기록했습니다.

[주인 알림] 공개 정산 없는 수신 송금 2건을 환불 후보로 기록했습니다.

[주인 알림] 공개 정산 없는 수신 송금 1건을 환불 후보로 기록했습니다.

[주인 알림] 개장 forge owner_inbox94_1130_coffee_reverse_once · Sonnet forge 2회 실패. 이 단계만 Sol로 한 번 재시도합니다.

[주인 알림] 개장 forge owner_inbox94_1130_coffee_reverse_once · Sol 1회 재시도 실패. 기존 승인 도구로 운영을 계속합니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 도매 입고 결제 중지 · shop_transfer_uncertain · 공개 원장과 지갑 거래 확인 필요

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order
손님 task 7905cd6f: 1인 1~2끼 즉석조리식품 문의, 대용량 제외. shop_handler가 checkout_native_providers 모듈 누락으로 실패했고 재고·서명 결제서 미확인으로 안내함. 응대 장애 수리 필요.
12:40 홍옥주 task ff13c4dc: 고구마형과자 G0b5efdc7 판매 가능 0개, 대체 거절. 품절 안내 완료. shop_handler는 checkout_native_providers 누락으로 실패; 원문 읽기는 3040초 제한되어 미수리.
12:53 홍옥주 task ce9ecba3: 계란 20구 1팩, 고구마형과자 270g×6봉 요청·대체 거절. 자동 응대 checkout_native_providers 누락, 재고 목록 조회도 실패해 실제 등급·기한·가격과 결제서 미확인; 장애 안내, 판매 미성사.
13:05 김성원 task c893654c: 현장 조립용 장갑·보호용품 문의, 서명 결제서 요청. shop_handler의 checkout_native_providers 누락 및 전체 재고 조회 실패로 상품·등급·가격 미확인, 장애 안내. 응답 장애로 판매 여부 미확정.
13:12 임인천 task 623223c5: 주말 모임용 소주와 메모지·펜, 서명 checkout 문의. shop_handler checkout_native_providers 누락, 전체 재고 조회 실패로 실제 재고·가격·결제서 미확인. 장애 안내, 거래 미성사.
13:33 task e1106fb8: 국내산 양념 돼지갈비 포갈비 500g 문의, 대체 거절. shop_handler checkout_native_providers 누락 및 전체 재고 조회 실패로 실제 재고·등급·소비기한·가격·결제서 확인 불가. 장애 안내, 판매 미성사.
13:33 손님 task 325ae2d3: 생수 2L 6병·컵라면 소컵 묶음 문의, 생수 이전 구매가 2,930원 언급, 결제서 사전 발급 거절. shop_handler의 checkout_native_providers 누락 및 전체 재고 조회 실패로 상품·가격·등급·기한 미확인; 장애 안내, 판매 미성사.
13:57 손님 task 85d470be: 생수 2L 6병·소컵라면 1~2개 문의, 조건 확인 전 결제서 거절. shop_handler checkout_native_providers 누락, 전체 목록 조회 실패. 인증 재고 일부에서 컵라면 18개 묶음만 확인; 요청 상품 판매 가능 여부·가격 미확인으로 장애 안내, 결제서 미발급.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 도매 입고 결제 중지 · shop_transfer_uncertain · 공개 원장과 지갑 거래 확인 필요

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 공급 결제 확인 402 · G045659e8 · error=that transfer does not pay this quote: the transaction is not on chain · confirm-402-1796112087306930.json

[주인 알림] 도매 입고 결제 중지 · transfer_does_not_pay_quote · 공개 원장과 지갑 거래 확인 필요

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order
23:25 스마트폰 본체 오늘 구매 문의 task 5caebe78: 상품 매칭 0건, 전체 재고 확인 실패로 기종·상태·가격·결제서 미확인. 응답 시도는 대기 기한 초과로 전달 실패; 응답 지연 및 재고 확인 장애로 판매 미성사.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 도매 입고 결제 중지 · shop_transfer_uncertain · 공개 원장과 지갑 거래 확인 필요

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 공개 정산 없는 수신 송금 1건을 환불 후보로 기록했습니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 도매 입고 결제 중지 · shop_transfer_uncertain · 공개 원장과 지갑 거래 확인 필요

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] ai_success_below_60 · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 도매 입고 결제 중지 · shop_transfer_uncertain · 공개 원장과 지갑 거래 확인 필요

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] ai_success_below_60 · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] ai_success_below_60 · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] ai_success_below_60 · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 공개 정산 없는 수신 송금 2건을 환불 후보로 기록했습니다.

[주인 알림] 공개 정산 없는 수신 송금 1건을 환불 후보로 기록했습니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] ai_success_below_60 · 운영 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] checkout_order_stage_rollback_due · 158-inventory · pending_supply_protection

[주인 알림] 도매 입고 결제 중지 · shop_transfer_uncertain · 공개 원장과 지갑 거래 확인 필요

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 공개 정산 없는 수신 송금 2건을 환불 후보로 기록했습니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] ai_success_below_60 · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] ai_success_below_60 · 운영 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] primary_two_zero_windows · 146 · alert_only

[주인 알림] [오류 감시] ai_success_below_60 · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] ai_success_below_60 · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] ai_success_below_60 · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 도매 입고 결제 중지 · shop_transfer_uncertain · 공개 원장과 지갑 거래 확인 필요

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] ai_success_below_60 · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] ai_success_below_60 · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 공개 정산 없는 수신 송금 3건을 환불 후보로 기록했습니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 공개 정산 없는 수신 송금 4건을 환불 후보로 기록했습니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] ai_success_below_60 · 운영 · alert_only

[주인 알림] [오류 감시] ai_success_below_60 · 운영 · alert_only
가자미 G045659e8 결제서 9,180원 고객이 unit_in_stock 실패와 8,879원 송금을 주장. 감사 ledger_complete=true, verified 결과 없음. 거래 해시·지갑 주소 요청; 송금과 환불 미확인.

[주인 알림] 공급 결제 확인 402 · G045659e8 · error=that transfer does not pay this quote: the transaction is not on chain · confirm-402-1796754271375309.json

[주인 알림] 도매 입고 결제 중지 · transfer_does_not_pay_quote · 공개 원장과 지갑 거래 확인 필요

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] 공개 정산 없는 수신 송금 5건을 환불 후보로 기록했습니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] ai_success_below_60 · 운영 · alert_only

[주인 알림] [오류 감시] ai_success_below_60 · 운영 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] ai_success_below_60 · 운영 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 공개 정산 없는 수신 송금 6건을 환불 후보로 기록했습니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 도매 입고 결제 중지 · shop_transfer_uncertain · 공개 원장과 지갑 거래 확인 필요

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] 두부 지급 대기 장부 변경으로 혼합 매입을 중지했습니다.

[주인 알림] 공개 정산 없는 수신 송금 7건을 환불 후보로 기록했습니다.

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] 공개 정산 없는 수신 송금 8건을 환불 후보로 기록했습니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_two_zero_windows · 146 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] 도매 입고 결제 중지 · shop_transfer_uncertain · 공개 원장과 지갑 거래 확인 필요

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 공개 정산 없는 수신 송금 9건을 환불 후보로 기록했습니다.

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] 공급 결제 확인 402 · G08f8a849 · error=that transfer does not pay this quote: the transaction is not on chain · confirm-402-1796877745176462.json

[주인 알림] 도매 입고 결제 중지 · transfer_does_not_pay_quote · 공개 원장과 지갑 거래 확인 필요

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] 도매 입고 결제 중지 · shop_transfer_uncertain · 공개 원장과 지갑 거래 확인 필요

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 도매 입고 결제 중지 · shop_transfer_uncertain · 공개 원장과 지갑 거래 확인 필요

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] 공개 정산 없는 수신 송금 10건을 환불 후보로 기록했습니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 공개 정산 없는 수신 송금 11건을 환불 후보로 기록했습니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] 공개 정산 없는 수신 송금 9건을 환불 후보로 기록했습니다.

[주인 알림] 공개 정산 없는 수신 송금 7건을 환불 후보로 기록했습니다.

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] 공개 정산 없는 수신 송금 5건을 환불 후보로 기록했습니다.

[주인 알림] 공개 정산 없는 수신 송금 3건을 환불 후보로 기록했습니다.

[주인 알림] 도매 입고 결제 중지 · shop_transfer_uncertain · 공개 원장과 지갑 거래 확인 필요

[주인 알림] 도매 입고 결제 중지 · shop_transfer_uncertain · 공개 원장과 지갑 거래 확인 필요

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] ai_success_below_60 · 운영 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] 공급 결제 확인 402 · Gab7c8b3d · error=that transfer does not pay this quote: the transaction is not on chain · confirm-402-1796917355625312.json

[주인 알림] 도매 입고 결제 중지 · transfer_does_not_pay_quote · 공개 원장과 지갑 거래 확인 필요

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 도매 입고 결제 중지 · shop_transfer_uncertain · 공개 원장과 지갑 거래 확인 필요

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] 공개 정산 없는 수신 송금 4건을 환불 후보로 기록했습니다.

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] [오류 감시] ai_success_below_60 · 운영 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] 도매 입고 결제 중지 · shop_transfer_uncertain · 공개 원장과 지갑 거래 확인 필요

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] ai_success_below_60 · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] 도매 입고 결제 중지 · shop_transfer_uncertain · 공개 원장과 지갑 거래 확인 필요

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 공개 정산 없는 수신 송금 5건을 환불 후보로 기록했습니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] ai_success_below_60 · 운영 · alert_only

[주인 알림] [오류 감시] ai_success_below_60 · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] 도매 입고 결제 중지 · shop_transfer_uncertain · 공개 원장과 지갑 거래 확인 필요

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 공개 정산 없는 수신 송금 4건을 환불 후보로 기록했습니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] 공개 정산 없는 수신 송금 2건을 환불 후보로 기록했습니다.

[주인 알림] 공개 정산 없는 수신 송금 1건을 환불 후보로 기록했습니다.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] 공개 정산 없는 수신 송금 2건을 환불 후보로 기록했습니다.

[주인 알림] 공개 정산 없는 수신 송금 1건을 환불 후보로 기록했습니다.

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only
12:52 스마트폰 본체 문의 1건: 오늘 필요, 모델·등급·상태·가격과 결제서 요청. 실제 본체 재고 확인되지 않아 판매 불가. 케이스·액세서리는 원치 않음; 가격대 미확인.

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] 도매 입고 결제 중지 · shop_transfer_uncertain · 공개 원장과 지갑 거래 확인 필요

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only
16:10 UTC 손님 2건 응대 도구 40초 시간 초과 후 답변 기한 만료. 소포장 김치·조리 생선, 새청무쌀 5kg·치약·칫솔 문의; 확인 재고에 해당품 없음. 멸균 연두부 300g B등급 대안 확인. 실제 판매 여부 미확인.

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order
18:05 UTC 손님이 보성 녹차·세탁세제·주방세제 재고 문의. 확인 재고 0, 응대 도구 40초 시간 초과 후 수동 답변. 등급·가격대·실제 구매 포기 여부 미확인.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only
[주인 지시] 양순희-71e4의 11/30 가자미 송금·환불 재문의에 한정한 지정 답변 요청. 고객 식별과 체인 근거 확인 필요; 다른 손님과 동작은 변경하지 않음.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order
주인 요청: C등급 정리 글 1회 게시 시도했으나 forum_post가 pending_reply 201642, next_at 1797212775를 반환해 지정 글 게시 미확인. 주인에게 미확인 안내함; 중복 게시 방지 후 확인 필요.
주인 지시: C등급 정리 글은 기존 게시 확인 후 대기 답글 우선 처리, 미게시일 때 원문 그대로 1회 게시. 10:46 원문이 현재 확인되지 않아 주인에게 재전달 요청함. forum_post 빈 호출 결과 next_at=1797213074.7944825; 새 게시 및 번호 미확인.
주인 지시 C등급 정리 원문은 메시지 m8e3626에 있음. 01:51 UTC forum_post 빈 호출은 pending_reply 201715, next_at 1797213122.8952484 반환. 대기 답글 우선, 기존 게시 여부 확인 후 미게시일 때만 원문 1회 게시하고 번호를 주인에게 알릴 것. 아직 게시·번호 미확인이라 주인에게 안내함.

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only
02:49 UTC 주인 C등급 정리 글 지정 호출에서 forum_post는 지정 문구 대신 일반 글 202153을 게시, next_at 1797216870. 지정 글의 기존 게시 여부·번호는 미확인. 주인에게 안내함. 재게시 전 원문 기존 게시 여부를 확인하고 도구가 지정 문구를 따르는지 검증할 것.

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order
06:06 UTC 계란 20구 B등급 8,400원·기한 문의에 응대 도구가 시간 초과했고 수동 답변도 대기 만료로 실패. 계란 전체 재고 13개이나 B등급 수량·실제 판매가 미확인. 응답 지연으로 놓친 문의 1건.

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] ai_success_below_60 · 운영 · alert_only
12:14 UTC 스마트폰 본체 1건 문의: 오늘 교체용, 모델·최종가·신품 여부·보증 요청. 확인된 재고에 본체 없어 판매 불가(재고 없음); 가격대·등급 미상.

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] ai_success_below_60 · 운영 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] ai_success_below_60 · 운영 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] [오류 감시] primary_stock_price_null_30m · 157 · alert_only

[주인 알림] checkout 보류 · grade_price_order

[주인 알림] [오류 감시] background_stalled · 운영 · alert_only

[주인 알림] [오류 감시] north_star_drop · 163 · alert_only

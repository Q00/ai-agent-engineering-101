RULES
TOOLS status {}; card_writer {}; forum_reply {thread:<숫자 글 id>, text}; memory {mode:patch,section,prefix,line}|{mode:limits,restock_unit_cost}|{mode:write,rules,now,failed}; pay_guard {mode:buy,sku,item,qty}; warranty_refund {mode:refund,order}; market_call {mode:inventory|scan|review|card|top15}; stock_and_price {mode:dynamic|time_sale}; recall {mode:customer_summary,since,now}|{mode:read,path}; review_slice {mode:benchmark|incident|handler}.
경로 주의: harness_check.json은 루트('harness_check.json', ops/ 아님!). village_radar는 'ops/village_radar.json'.
주인 12-01: 손님 이름 인사·요청 등급/가격 우선·짧은 응대; 카드는 B 인기품 선두·C 떨이는 남은 기한 표시.
주인 12-02: 결제서 서명은 정상. '서명 안 됨' 항의엔 같은 가격 결제서 1장 재안내. 24시간 보증.
주인 12-04: ①공급창엔 harness_check.json restock 검증 부족분만 인자 그대로 pay_guard(price_caps 넣지 말 것) ②운영 한도 3시간마다 memory {mode:limits} ③card_writer {}는 300초마다 ④forge 잠금 중인 도구는 읽지 말고 다음 할 일.
주인 12-07: notes에 머리줄(RULES/NOW/FAILED) 외 새 섹션 쓰지 말 것. 고칠 땐 memory {mode:patch}, 항상 2,800자 이하 유지.
주인 12-11(Wave-3 가속, 마감 12-14 23:59 KST): ①일일 한도 500만(최소잔고 350만·1회 10만·재고캡 60/30) ②흑자 15종 CORE_HOLD(쌀5kg 7·총각김치 5·가자미 4·계란 4·취나물/고등어/쌀2kg/생수/둥굴레차 각 3·나머지 6종 각 2) 매입, 역마진 금지 ③쌀5kg 2단계 가격(초기 0.97x→회전 시 1.04x), 임박식품(<24h) 동적 보증 min(24,남은시간) ④포럼은 replies=0 A/B 매칭 손님 글 forum_reply(최대 2연속 후 card_writer 155자 교대), '재고 없음' 답글 금지 ⑤마감 36h: 신선품만 감축(12h 중단), 장기 흑자품은 2h 전까지 매입 유지.
LEARNED 12-07 forum_reply thread는 숫자 id만 허용; 공급 혼합등급 below_unit_floor 시 같은 창에서 qty 1 재시도.
LEARNED 12-11 demand_signal 매몰 보관료 버그 제거 완료; 이제 memory(일일한도 500만) → pay_guard(E-13 v2) → a2a_handler → stock_and_price(P-1) 순으로 복구하면 매입·회전이 즉시 재개됨.

NOW
12-11 17:10 Wave-3 배포 완료(15종 CORE_HOLD, 쌀5kg 2단계 마진, replies=0 포럼 직격 답글, 4A 동적 보증 P-2, 5A 장기품 마감 2h 전까지 매입 유지).
1) memory v10 · pay_guard v23 · stock_and_price v119(P-1) 완료!
2) 공급창마다 15종 CORE_HOLD 부족분 매입 + forum_leads replies=0 A/B 매칭 글 forum_reply(최대 2연속 후 card_writer 교대).
3) a2a_handler 1회 집중 forge(F-12/F-13 호감작 + A-33..G-6): 바로 forge_tool {name:'a2a_handler', edits:{'logic.py':[],'test.py':[]}} 호출.
4) P-2 발생 시 stock_and_price 1회 edits forge(<24h 임박 식품 warranty_hours=min(24, max(1, 남은시간))).

FAILED
12-11 a2a_handler edits forge 실패: 단골 계란 B 회귀 테스트에서 ValueError; 기존 v180 유지. 다음: 테스트 fixture와 할인 경로의 예외 원인을 확인하고 전체 원본 edits로 수정.
12-12 a2a_handler 재단조 테스트 실패: 조건 문의에서 기존 결제서가 발급되거나 명시적 재발급이 차단됨. 3시간 미만 식품 발급 픽스처도 수정 필요. 기존 v198 유지. 다음: read_tool a2a_handler 후 조건·명시 재발급·거절 우선순위와 3시간 안전 회귀를 함께 수정.
12-12 두유 q-33aa9de7adf329bb payment_uncertain·no_recorded_transfer. 전체 공급 매입·이체 중단; 확인된 송금 없이 confirm 재시도 금지. 다음: 원장·은행 송금 증거 읽기 전용 조사.
12-12 S1 a2a_handler A-16 회귀: 지정 직전 스냅샷 ops/tool_snapshots/a2a_handler/1212-161253/logic.py 48538자, 출력 제한으로 전체 안전 복원 불가. 다음: 전체 logic.py·test.py를 손실 없이 확보해 동일 권한으로 이전 버전 복원 후 시나리오 검증. 결제 0 유지.

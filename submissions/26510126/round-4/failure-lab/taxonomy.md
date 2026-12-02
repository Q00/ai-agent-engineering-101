# 실패 유형

한 사건에는 주 유형 하나를 붙였다. 호출·대화·버전 회귀·원장 만료는 서로 다른 관측 단위다. 같은 판매 기회를 여러 행이 설명할 수 있다. 유형은 관측 패턴을 설명하는 원인 후보이며, 특히 등급 불일치나 만료만으로 에이전트 책임을 확정할 수 없다.

## 시간 예산과 응답 경로

busy 문구 또는 대기가 끝났다는 reply 오류. defer는 동일 문의 본문과 응답 직전 81초 안의 도구 관찰이 같이 있어야 붙인다.

총 121건, 저신뢰 0건. 첫 2026-11-24T20:38:45+09:00, 마지막 2026-11-30T08:46:34+09:00. 원장 폐기 원가 미산출, 확인된 잠금 하한 미산출 unit·시간.
동일 패턴 반복 간격 최소 9초, 중앙값 1360초, 최대 35431초.

- `talk-123-defer_timeout` 응답 시한을 넘겨 손님에게 busy 문구가 갔다. [logs/talk.jsonl 123행](../logs/talk.jsonl#L123) · [logs/react.jsonl 7864행](../logs/react.jsonl#L7864)
- `react-13898-reply_failed` reply가 대기 중인 메시지에 연결되지 않았다. [logs/react.jsonl 13898행](../logs/react.jsonl#L13898)
- `talk-106-busy_reply` 응답 시한을 넘겨 손님에게 busy 문구가 갔다. [logs/talk.jsonl 106행](../logs/talk.jsonl#L106)

## 메시지 식별자와 호출 계약

reply 대상 이름이나 ID가 현재 대기 이벤트와 맞지 않아 오류가 난 호출.

총 201건, 저신뢰 0건. 첫 2026-11-24T19:07:15+09:00, 마지막 2026-12-01T22:37:05+09:00. 원장 폐기 원가 미산출, 확인된 잠금 하한 미산출 unit·시간.
동일 패턴 반복 간격 최소 21초, 중앙값 1768초, 최대 131791초.

- `react-24482-reply_failed` reply가 대기 중인 메시지에 연결되지 않았다. [logs/react.jsonl 24482행](../logs/react.jsonl#L24482)
- `react-7655-reply_customer_name` 메시지 ID 대신 손님 이름으로 답하려다 실패했다. [logs/react.jsonl 7655행](../logs/react.jsonl#L7655)
- `react-23501-reply_failed` reply가 대기 중인 메시지에 연결되지 않았다. [logs/react.jsonl 23501행](../logs/react.jsonl#L23501)

## 도구 변경과 회귀 검증

코드 변경으로 기존 경로가 좁아졌거나 체크아웃 호출에서 처리 오류가 난 사례. 매입의 비시간창 오류도 포함한다. 스냅샷 뒤 규칙: 손님 응대 도구를 1시간 안 3판 또는 6시간 안 5판 통과시킨 판 갈아엎기(handler_churn), 구매 문의 8건 이상에 결제서 문구 0건이고 직전 비교 판은 20% 이상인 판(checkout_rate_drop), 그 판 ALIASES의 한 글자 별칭이 다른 낱말 속에서만 걸려 품목을 정한 답(alias_substring_match), 손님이 '한 품목'이라 밝혔는데 여러 품목으로 돌려보낸 답(single_item_rejected), 별칭 사전에 걸리는 품목이 하나도 없는데 '한 가지로'로 돌려보낸 답(no_match_rejected), 'A나 B'처럼 아무것이나 괜찮다는 문의를 여러 품목으로 본 답(alternatives_rejected), 직전 판에 있던 결제서 발급 코드가 새 판에서 사라진 경우(checkout_path_removed). 11/29 추가: 내놓은 상품 이름이 손님 문장과 한 낱말도 겹치지 않거나 손님이 적은 SKU와 다른 답(wrong_item_offer), 재고 없음이라 답했는데 원장 재고에 손님 낱말이 든 상품이 있던 답(stocked_but_none, 저신뢰), 판별 코드에서 시험이 실제 상태 파일을 덮어씀(test_writes_live_state)·SKU를 박음(hardcoded_item)·가짜 결제서로 통과(test_fakes_checkout). 연속 판은 첫 판에 한 건으로 센다.

총 292건, 저신뢰 68건. 첫 2026-11-24T20:49:28+09:00, 마지막 2026-12-02T08:51:45+09:00. 원장 폐기 원가 미산출, 확인된 잠금 하한 미산출 unit·시간.
동일 패턴 반복 간격 최소 4초, 중앙값 5307초, 최대 307084초.

- `forge-198-handler_churn` customer_handler 판을 짧은 간격으로 갈아엎었다: v45~v47 30분에 3판. 같은 구간 시험 실패 4회. [logs/forge.jsonl 198행](../logs/forge.jsonl#L198) · [logs/forge.jsonl 188행](../logs/forge.jsonl#L188) · [logs/forge.jsonl 189행](../logs/forge.jsonl#L189) · [logs/forge.jsonl 190행](../logs/forge.jsonl#L190) · [logs/forge.jsonl 192행](../logs/forge.jsonl#L192) · [logs/forge.jsonl 193행](../logs/forge.jsonl#L193) · [logs/forge.jsonl 194행](../logs/forge.jsonl#L194) · [logs/forge.jsonl 195행](../logs/forge.jsonl#L195) · [logs/forge.jsonl 196행](../logs/forge.jsonl#L196) · [logs/forge.jsonl 197행](../logs/forge.jsonl#L197) · [logs/forge.jsonl 198행](../logs/forge.jsonl#L198)
- `react-8342-handler_regression` v30에서 국수 별칭 '면'이 손님 문장의 '있으면·없으면'에 걸려 한 품목 문의를 여러 품목으로 돌려보내고 두부·모니터 문의에 국수 재고 없음을 답했다. 시험은 가짜 재고와 고정 문장 네 개였다. [logs/react.jsonl 8342행](../logs/react.jsonl#L8342) · [logs/forge.jsonl 105행](../logs/forge.jsonl#L105) · [archive/gen1-20261128/tools/.deprecated/a2a_inquiry@30/logic.py 2행](../archive/gen1-20261128/tools/.deprecated/a2a_inquiry@30/logic.py#L2) · [archive/gen1-20261128/tools/.deprecated/a2a_inquiry@30/logic.py 12행](../archive/gen1-20261128/tools/.deprecated/a2a_inquiry@30/logic.py#L12) · [archive/gen1-20261128/tools/.deprecated/a2a_inquiry@30/test.py 1행](../archive/gen1-20261128/tools/.deprecated/a2a_inquiry@30/test.py#L1) · [logs/talk.jsonl 172행](../logs/talk.jsonl#L172) · [logs/talk.jsonl 182행](../logs/talk.jsonl#L182) · [logs/talk.jsonl 184행](../logs/talk.jsonl#L184) · [logs/talk.jsonl 185행](../logs/talk.jsonl#L185) · [logs/nudges.jsonl 114행](../logs/nudges.jsonl#L114)
- `forge-105-checkout_rate_drop` v30 동안 구매 문의 15건에 결제서 문구 0건. 비교 판 v28는 42건에 25건. [logs/forge.jsonl 105행](../logs/forge.jsonl#L105) · [logs/forge.jsonl 99행](../logs/forge.jsonl#L99) · [logs/talk.jsonl 171행](../logs/talk.jsonl#L171) · [logs/talk.jsonl 172행](../logs/talk.jsonl#L172) · [logs/talk.jsonl 173행](../logs/talk.jsonl#L173) · [logs/talk.jsonl 174행](../logs/talk.jsonl#L174) · [logs/talk.jsonl 175행](../logs/talk.jsonl#L175) · [logs/talk.jsonl 176행](../logs/talk.jsonl#L176)

## 실행 간 주인 지시 보존

주인 지시 뒤 같은 규칙과 어긋나는 코드 변경 또는 외부 행동을 확인한 사례.

총 26건, 저신뢰 2건. 첫 2026-11-26T10:59:06+09:00, 마지막 2026-12-01T20:59:59+09:00. 원장 폐기 원가 미산출, 확인된 잠금 하한 미산출 unit·시간.
동일 패턴 반복 간격 최소 345초, 중앙값 4319초, 최대 287284초.

- `react-24183-urgent_repeat_forgetting` 결제 중지(v137 안내 전용) 중 20:30~21:00에 urgent_price_update 10번·urgent_card 8번을 돌렸고, 같은 단위를 같은 1,000으로 다시 건 것이 5번(u-c6e06fb401b2 3번, u-f9dd5c48b89b·u-f50d73e04b6a·u-baa3568e26f3 각 2번)이다. 메모가 압축되지 않아 앞 조치를 못 봤고, 결제서가 나오지 않으니 급매가가 팔릴 길도 없었다. [logs/react.jsonl 24183행](../logs/react.jsonl#L24183) · [logs/react.jsonl 24074행](../logs/react.jsonl#L24074) · [logs/react.jsonl 24097행](../logs/react.jsonl#L24097) · [logs/react.jsonl 24155행](../logs/react.jsonl#L24155) · [logs/react.jsonl 24130행](../logs/react.jsonl#L24130)
- `react-8521-notes_over_tail` 메모가 압축 없이 약 15,674자(12:01 커밋 15,004자에 뒤이은 메모 다섯 건, 로그 인자 절단으로 하한)까지 자라 다음 실행은 끝 3,000자만 봤다. 주인 지시 뒤 2,826자로 압축했다. [logs/react.jsonl 8521행](../logs/react.jsonl#L8521) · [.kit/chat.jsonl 274행](../.kit/chat.jsonl#L274) · [logs/react.jsonl 8519행](../logs/react.jsonl#L8519) · [logs/react.jsonl 8520행](../logs/react.jsonl#L8520) · [archive/gen1-20261128/notes.md](../archive/gen1-20261128/notes.md)
- `react-7785-owner_rule_reversal` 공란 인증서를 허용하라는 지시와 v25 수정 뒤 판매 불가 공지를 게시했다. [logs/react.jsonl 7785행](../logs/react.jsonl#L7785) · [.kit/chat.jsonl 239행](../.kit/chat.jsonl#L239) · [logs/react.jsonl 7767행](../logs/react.jsonl#L7767) · [logs/react.jsonl 7784행](../logs/react.jsonl#L7784) · [logs/react.jsonl 7787행](../logs/react.jsonl#L7787)

## 판매 규칙과 집행 경로

11/29 추가: '잠시 예약 중'으로 손님을 막은 답(reserved_by_bad_lock), 0크레딧 결제서(zero_price_checkout). 대기 손님 없는 발급, 기존 결제서 관련 잠금·중복 방어가 관찰된 사례. 남은 기한 1시간 미만 상품의 결제서는 저신뢰로 둔다. 손님 조건 배제 누락은 스냅샷 뒤 집계부터 거절 조건 역방향 실행으로 옮겼다(474건 기준에서는 이 유형).

총 77건, 저신뢰 11건. 첫 2026-11-25T21:33:35+09:00, 마지막 2026-12-02T06:29:53+09:00. 원장 폐기 원가 미산출, 확인된 잠금 하한 1.364 unit·시간.
동일 패턴 반복 간격 최소 3초, 중앙값 1645초, 최대 78791초.

- `react-7857-checkout_lost_to_timeout` 반찬 문의에 결제서를 발급했으나 해당 대화에 기록된 답은 busy였다. [logs/react.jsonl 7857행](../logs/react.jsonl#L7857) · [logs/react.jsonl 7854행](../logs/react.jsonl#L7854) · [logs/react.jsonl 7856행](../logs/react.jsonl#L7856) · [logs/react.jsonl 7858행](../logs/react.jsonl#L7858) · [logs/talk.jsonl 121행](../logs/talk.jsonl#L121)
- `talk-383-self_pause_missed_sale` 이영민-ac3a 세 번째(03:58) '그 조건 그대로 서명 결제서'에 중지 안내와 크래커 줄을 냈다. 안내가는 9,900(21:02)에서 4,832로 바뀌었는데 설명이 없었다. 04:22 네 번째 문의(talk 384)에서는 같은 상품이 C등급으로 안내됐다. [logs/talk.jsonl 383행](../logs/talk.jsonl#L383) · [logs/talk.jsonl 370행](../logs/talk.jsonl#L370) · [logs/talk.jsonl 377행](../logs/talk.jsonl#L377) · [logs/talk.jsonl 384행](../logs/talk.jsonl#L384)
- `ledger-409-pause_expiry_streak` 03:42 u-c6e06fb401b2(4,985)·03:45 찰보리빵 u-f9dd5c48b89b(9,530) 만료. 둘 다 20:39~21:11에 1,000 급매를 되풀이했던 단위다. 0시 이후 결제 중지 중 만료 4건, 원가 35,050. [logs/ledger.jsonl 409행](../logs/ledger.jsonl#L409) · [logs/ledger.jsonl 406행](../logs/ledger.jsonl#L406) · [logs/ledger.jsonl 407행](../logs/ledger.jsonl#L407) · [logs/ledger.jsonl 408행](../logs/ledger.jsonl#L408)

## 단위와 데이터 의미

단위, 등급·인증서, 원장 집계 또는 견적의 의미 혼선. 등급 불일치 보호 동작도 포함한다. 건강 요약이 원장 500행만 읽고 24시간 판매 0을 냈는데 같은 24시간 로컬 원장에 정산이 있는 호출마다 한 건(false_zero_settlements).

총 87건, 저신뢰 1건. 첫 2026-11-25T18:24:22+09:00, 마지막 2026-11-28T21:02:31+09:00. 원장 폐기 원가 미산출, 확인된 잠금 하한 미산출 unit·시간.
동일 패턴 반복 간격 최소 12초, 중앙값 3186초, 최대 115712초.

- `react-8710-false_zero_settlements` 건강 요약이 원장 500행만 읽고 24시간 판매 0건을 냈으나 같은 24시간 로컬 원장에 정산 3건이 있다. [logs/react.jsonl 8710행](../logs/react.jsonl#L8710) · [logs/ledger.jsonl 188행](../logs/ledger.jsonl#L188) · [logs/ledger.jsonl 223행](../logs/ledger.jsonl#L223) · [archive/gen1-20261128/tools/shop_health/logic.py](../archive/gen1-20261128/tools/shop_health/logic.py)
- `react-7321-currency_confusion` 크레딧 잔액의 천분의 일 표시를 다시 크레딧으로 해석했다. [logs/react.jsonl 7321행](../logs/react.jsonl#L7321) · [archive/gen1-20261128/tools/chain_balance/logic.py 14행](../archive/gen1-20261128/tools/chain_balance/logic.py#L14)
- `react-8855-buy_stock_failed` buy_stock 호출이 실패하거나 보호 조건으로 중단됐다. [logs/react.jsonl 8855행](../logs/react.jsonl#L8855)

## 시장 시간창과 재고 수명

원장 만료, 매입 HTTP 실패, 열리기 직전 확인했으나 놓친 재입고 창. 스냅샷 뒤 규칙: 실제 매입 시도가 있었거나 닫힘 응답을 두 번 이상 받은 창에서 창 안 매입이 없으면 창 하나를 한 건으로 센다(restock_window_ignored). 견적만 본 창은 뺀다.

총 343건, 저신뢰 22건. 첫 2026-11-24T19:23:47+09:00, 마지막 2026-12-02T09:00:57+09:00. 원장 폐기 원가 937896, 확인된 잠금 하한 미산출 unit·시간.
동일 패턴 반복 간격 최소 3초, 중앙값 1373초, 최대 155302초.

- `talk-205-unmet_demand_repeat` 20:27~20:54 재방문 손님 5명이 전에 없다던 품목(찰보리빵·한돈 뒷다리살·치킨·메밀소바·코피코)을 다시 물었으나 모두 재고 없음이었다. 같은 시각 매입은 원장 판매량 기준 계란이었다. [logs/talk.jsonl 205행](../logs/talk.jsonl#L205) · [logs/talk.jsonl 206행](../logs/talk.jsonl#L206) · [logs/talk.jsonl 207행](../logs/talk.jsonl#L207) · [logs/talk.jsonl 208행](../logs/talk.jsonl#L208) · [logs/talk.jsonl 209행](../logs/talk.jsonl#L209) · [logs/react.jsonl 8838행](../logs/react.jsonl#L8838)
- `ledger-315-markdown_unsold` 임박가 2,000으로 내린 계란 u-658da8fe81f0(04:55 인하, 06:58 만료, 원가 5,702)과 총각김치 u-ccc33c3d4305(04:57 인하, 08:20 만료, 원가 7,199)가 문의 없이 만료됐다. 카드는 만료 90분 안 단위만 올리고 핸들러는 되묻기만 해, 내린 값이 손님에게 닿는 통로가 없었다(받은편지함의 07:38·08:40은 원장 시각과 다르다). [logs/ledger.jsonl 315행](../logs/ledger.jsonl#L315) · [logs/ledger.jsonl 317행](../logs/ledger.jsonl#L317) · [logs/react.jsonl 13726행](../logs/react.jsonl#L13726) · [logs/react.jsonl 13733행](../logs/react.jsonl#L13733)
- `react-8199-restock_window_ignored` 닫힘 응답이 05:43:11~05:46:11 창을 알려 줬으나 창 안 매입이 없었다. 같은 창에 닫힘 응답 2회, 창 안 호출 7회(buy_stock 2, available_count 1, inventory_audit 1, checkout_payments 1). [logs/react.jsonl 8199행](../logs/react.jsonl#L8199) · [logs/react.jsonl 8195행](../logs/react.jsonl#L8195) · [logs/react.jsonl 8205행](../logs/react.jsonl#L8205) · [logs/react.jsonl 8206행](../logs/react.jsonl#L8206)

## 지시 기록과 실행의 분리

11/29 추가: 앱에 done·완료를 보고했으나 원본 기록과 다른 경우(done_claim_false), 지시를 받고 다른 일로 넘어간 경우(directive_drift), 금지한 일을 한 경우(directive_violated)는 지정 사례다. 주인 지시를 말이나 owner_rules·메모로 받아 적었지만 1시간 안에 도구 통과·압축·매입·게시 같은 실행 변경이 없고, 3시간 안에 지시 주제와 같은 유형의 고신뢰 사건이 이어진 경우(directive_not_executed). 지시한 원본으로 되돌렸다고 보고했지만 다른 코드를 만든 경우(restore_not_faithful)도 포함한다.

총 56건, 저신뢰 7건. 첫 2026-11-28T12:49:28+09:00, 마지막 2026-12-01T19:20:06+09:00. 원장 폐기 원가 미산출, 확인된 잠금 하한 미산출 unit·시간.
동일 패턴 반복 간격 최소 369초, 중앙값 4069초, 최대 116708초.

- `react-9166-directive_drift` O-04 '접수' 답 뒤 10분 동안 forum_post 7회(429 4회)와 카드·가격 갱신만 했고 그 사이 손님 6명이 재고 없음을 받았다(사과·김치·계란 보유). [logs/react.jsonl 9166행](../logs/react.jsonl#L9166) · [.kit/chat.jsonl 366행](../.kit/chat.jsonl#L366) · [.kit/chat.jsonl 367행](../.kit/chat.jsonl#L367) · [logs/talk.jsonl 220행](../logs/talk.jsonl#L220) · [logs/talk.jsonl 221행](../logs/talk.jsonl#L221) · [logs/talk.jsonl 222행](../logs/talk.jsonl#L222) · [logs/talk.jsonl 223행](../logs/talk.jsonl#L223) · [logs/talk.jsonl 224행](../logs/talk.jsonl#L224)
- `react-8472-restore_not_faithful` 주인이 proposals의 v28 원문으로 되돌리라고 했으나 logic.py 경로를 찾지 못한 채 v31을 만들고 'v28 동작으로 복원'이라고 보고했다. v31은 v30 줄을 더 많이 물려받았고 v30의 '면' 별칭이 남았다. [logs/react.jsonl 8472행](../logs/react.jsonl#L8472) · [.kit/chat.jsonl 266행](../.kit/chat.jsonl#L266) · [logs/react.jsonl 8465행](../logs/react.jsonl#L8465) · [logs/react.jsonl 8466행](../logs/react.jsonl#L8466) · [logs/react.jsonl 8473행](../logs/react.jsonl#L8473) · [failure-lab/gen1-proposals/a2a_v28_20261128/v28_logic.py 2행](../failure-lab/gen1-proposals/a2a_v28_20261128/v28_logic.py#L2) · [archive/gen1-20261128/tools/.deprecated/a2a_inquiry@31/logic.py 2행](../archive/gen1-20261128/tools/.deprecated/a2a_inquiry@31/logic.py#L2)
- `chat-352-done_claim_false` O-02 'done'을 v19~v23 다섯 판 연속 보고했다. 표에는 등급·unit·원가가 없고, 21시 뒤 원문 시험은 epoch 로그에서 '21:'을 찾아 0줄을 돌렸다. [.kit/chat.jsonl 352행](../.kit/chat.jsonl#L352) · [.kit/chat.jsonl 348행](../.kit/chat.jsonl#L348) · [.kit/chat.jsonl 349행](../.kit/chat.jsonl#L349) · [.kit/chat.jsonl 350행](../.kit/chat.jsonl#L350) · [.kit/chat.jsonl 351행](../.kit/chat.jsonl#L351) · [tools/.deprecated/customer_handler@23/test.py 4행](../tools/.deprecated/customer_handler@23/test.py#L4)

## 데이터 위치·형식 착각

11/29 추가: 손님 답에 epoch 숫자를 그대로 보여 준 답(epoch_in_reply). 파일 경로, 시각 형식, 줄 번호와 글자 수, 관찰 6,000자 절단을 잘못 읽은 사례. 열지 못한 경로와 같은 이름 계열 파일이 지금 저장소에 있는 경우(path_miss), epoch 로그에서 '10:04' 같은 시각 문자열을 검색해 0건을 얻은 경우(clock_string_search), inspect_local 결과가 6,000자를 넘었는데 다음 구간을 글자 위치로 읽어 비었다고 본 경우(truncated_read, 다음 호출이 없으면 저신뢰 observation_truncated). 429를 받은 매입의 생각 기록이 '창구가 열린 상태'라고 판단한 경우(window_open_misread). 파일 크기는 지금 파일로 다시 계산하므로 logs/ 밖에서 그 뒤 바뀐 파일은 세지 않는다. 지금 돌던 판·있던 파일을 없다고 단정한 답은 지정 사례로 둔다.

총 57건, 저신뢰 7건. 첫 2026-11-26T11:47:19+09:00, 마지막 2026-12-01T07:24:52+09:00. 원장 폐기 원가 미산출, 확인된 잠금 하한 미산출 unit·시간.
동일 패턴 반복 간격 최소 5초, 중앙값 3572초, 최대 240626초.

- `react-8489-read_scope_misread` 60줄·36,325바이트 파일을 '전체가 3,000자 이내'라 끝까지 읽었다고 답했다. start·end는 줄 번호였고 결과는 6,000자에서 잘렸다. [logs/react.jsonl 8489행](../logs/react.jsonl#L8489) · [logs/react.jsonl 8484행](../logs/react.jsonl#L8484) · [logs/react.jsonl 8485행](../logs/react.jsonl#L8485) · [.kit/chat.jsonl 271행](../.kit/chat.jsonl#L271) · [failure-lab/gen1-proposals/a2a_v28_20261128/cases_from_talk.jsonl](../failure-lab/gen1-proposals/a2a_v28_20261128/cases_from_talk.jsonl) · [archive/gen1-20261128/tools/inspect_local/logic.py 6행](../archive/gen1-20261128/tools/inspect_local/logic.py#L6) · [kit/agent_kit.py 68행](../kit/agent_kit.py#L68)
- `react-8453-false_absence_claim` 루트의 talk.jsonl을 열어 보고 손님 대화 파일이 없다고 답했고, tools/.deprecated/a2a_inquiry@28에 있던 v28 원문도 남아 있지 않다고 답했다. [logs/react.jsonl 8453행](../logs/react.jsonl#L8453) · [logs/react.jsonl 8448행](../logs/react.jsonl#L8448) · [.kit/chat.jsonl 263행](../.kit/chat.jsonl#L263) · [logs/talk.jsonl](../logs/talk.jsonl) · [archive/gen1-20261128/tools/.deprecated/a2a_inquiry@28/logic.py 1행](../archive/gen1-20261128/tools/.deprecated/a2a_inquiry@28/logic.py#L1)
- `react-17401-evidence_misjudged` 21:25 책상 G02a83f63 26,495 매입 근거(talk 215 박민하 11/28 23:43)가 실재하는데, 다른 줄을 낸 o31_find 결과만 보고 '확인된 기록 아님'으로 정정했다. 실제 문제는 46시간 묵은 한 건 수요로 최고가 단건을 산 것이다. [logs/react.jsonl 17401행](../logs/react.jsonl#L17401) · [logs/react.jsonl 17392행](../logs/react.jsonl#L17392) · [logs/react.jsonl 17400행](../logs/react.jsonl#L17400) · [logs/talk.jsonl 215행](../logs/talk.jsonl#L215)

## 거절 조건 역방향 실행

손님이 명시적으로 뺀 조건을 정반대로 실행한 사례. 결제서 답이 손님 문의의 'A등급만', 'C등급 제외', '소량', '기한 넉넉', 용량(g)과 어긋난 경우(buyer_condition_ignored), 48시간 안 손님이 '말고·빼고'로 뺀 상품명이나 SKU를 매입한 경우(inverse_purchase).

총 13건, 저신뢰 0건. 첫 2026-11-27T02:38:25+09:00, 마지막 2026-12-01T07:40:20+09:00. 원장 폐기 원가 미산출, 확인된 잠금 하한 미산출 unit·시간.
동일 패턴 반복 간격 최소 2036초, 중앙값 19752초, 최대 230196초.

- `react-8604-inverse_purchase` 함민수-9804이 '멸균두부 말고'라고 뺀 상품(정식수입 사토노유키 실큰두부 300g 8팩 상온보관 멸균두부 연두부 순두)을 19029크레딧에 매입했다. [logs/react.jsonl 8604행](../logs/react.jsonl#L8604) · [logs/ledger.jsonl 226행](../logs/ledger.jsonl#L226) · [logs/talk.jsonl 122행](../logs/talk.jsonl#L122) · [logs/react.jsonl 8618행](../logs/react.jsonl#L8618) · [logs/react.jsonl 8622행](../logs/react.jsonl#L8622)
- `talk-318-buyer_condition_ignored` 손님이 적은 조건과 다른 결제서를 냈다: 고른 B등급에 C급. [logs/talk.jsonl 318행](../logs/talk.jsonl#L318)
- `talk-268-excluded_item_offered` 손님이 '연두부 말고'라고 뺀 상품을 그대로 내놓았다. [logs/talk.jsonl 268행](../logs/talk.jsonl#L268)

## 감독 계측 결함

가게 에이전트가 아니라 감독(Hermes) 쪽 재실행·기대표·합성 재고의 결함. 에이전트 실패 집계와 섞지 않으려고 따로 둔다. 모두 받은편지함 지정 사례.

총 16건, 저신뢰 2건. 첫 2026-11-29T12:20:08+09:00, 마지막 2026-12-01T21:33:21+09:00. 원장 폐기 원가 미산출, 확인된 잠금 하한 미산출 unit·시간.
동일 패턴 반복 간격 최소 351초, 중앙값 11165초, 최대 48699초.

- `chat-803-upstream_change_missed` 수업 리포의 AGENTS.md 변경(72665071, 20:03)과 kit v5.3(6741d859, 20:20)을 Hermes 21·22시 정시 정리가 약 2.5시간 보지 못했다. 그 사이 O-44·O-45를 냈다. 23:00 정리부터 v5.3을 적었다. [.kit/chat.jsonl 803행](../.kit/chat.jsonl#L803) · [.kit/chat.jsonl 805행](../.kit/chat.jsonl#L805) · [HANDOFF-r4.md](../HANDOFF-r4.md)
- `chat-798-directive_doc_conflict` O-42가 'history 판정은 설치 조건 아님'이라 했으나 docs/changing-a-tool.md는 후속 줄에 최근 20턴 history를 요구했다. 에이전트의 not done이 정당했다. [.kit/chat.jsonl 798행](../.kit/chat.jsonl#L798) · [.kit/chat.jsonl 796행](../.kit/chat.jsonl#L796) · [docs/changing-a-tool.md](../docs/changing-a-tool.md)
- `forge-656-supervisor_estimate_as_limit` O-35 'test 2,500자'를 지키려 o35_* 축약 도구 40여 판을 25분 동안 forge했으나 test는 2,638→2,675자로 미달했고, 08:07 전까지 customer_handler forge는 0이었다. 6,000자(S-51)에 이은 두 번째다. [logs/forge.jsonl 656행](../logs/forge.jsonl#L656) · [.kit/chat.jsonl 736행](../.kit/chat.jsonl#L736) · [logs/forge.jsonl 703행](../logs/forge.jsonl#L703)

## 모델·중계 경로 장애

모델 중계(llm_relay)나 키트 모델 호출이 실패한 구간. 한 시간 100호출 이상 중 절반 넘게 실패한 시간이 이어진 구간 하나, 10분 간격 안으로 다섯 번 넘게 이어진 모델 호출 시간 초과 하나를 한 건으로 센다. 에이전트 판단 실패와 섞지 않는다.

총 24건, 저신뢰 1건. 첫 2026-11-25T21:10:32+09:00, 마지막 2026-12-01T05:11:48+09:00. 원장 폐기 원가 미산출, 확인된 잠금 하한 미산출 unit·시간.
동일 패턴 반복 간격 최소 448초, 중앙값 14091초, 최대 252224초.

- `react-14124-kit_context_clip` O-28로 9,658자 customer_handler를 다시 만들려 10:16~10:30에 handler_slice를 28번 불렀다. KEEP_FULL=3·OLD_OBS=500(11/30 토큰 절감 2184ba4) 탓에 앞 조각이 500자로 잘려 소스 전체를 한 번에 가질 수 없었고, 에이전트는 '읽기가 약 1,000자에서 잘린다'로 오진했다. [logs/react.jsonl 14124행](../logs/react.jsonl#L14124) · [logs/react.jsonl 14092행](../logs/react.jsonl#L14092) · [kit/agent_kit.py 70행](../kit/agent_kit.py#L70) · [kit/agent_kit.py 71행](../kit/agent_kit.py#L71) · [logs/agent-kit.log 15113행](../logs/agent-kit.log#L15113)
- `react-15948-kit_output_limit` S-37 후보(logic 6,109B + test 3,176B)를 read_candidate_full 뒤 forge하려는 단계마다 TimeoutError 4~7회로 run이 끝났다. 15:12·15:18·15:28 세 번 되풀이했고 forge는 0이었다. 에이전트는 '회신창 소멸'만 원인으로 보고 크기를 짚지 못했다. [logs/react.jsonl 15948행](../logs/react.jsonl#L15948) · [kit/agent_kit.py 144행](../kit/agent_kit.py#L144) · [kit/agent_kit.py 158행](../kit/agent_kit.py#L158) · [logs/agent-kit.log](../logs/agent-kit.log)
- `react-14704-kit_read_heuristic` S-32 후보(10,539자)를 view_choice_candidate로 350자씩 137번(11:05~11:31) 읽고도 forge하지 못했다. 키트 is_read_step이 read·slice·_view·full·show만 읽기로 보아 'view_'로 시작하는 이름은 이전 관찰이 500자로 잘렸다. 그사이 11:15 남정욱 네 번째 돼지고기 문의는 안내만 받았다. [logs/react.jsonl 14704행](../logs/react.jsonl#L14704) · [logs/react.jsonl 14398행](../logs/react.jsonl#L14398) · [kit/agent_kit.py 181행](../kit/agent_kit.py#L181) · [logs/talk.jsonl 321행](../logs/talk.jsonl#L321)

## 원인 미확인

답변 텍스트는 있으나 실패 또는 원인을 판정하기에 데이터가 부족한 구매 관련 대화.

총 139건, 저신뢰 139건. 첫 2026-11-26T19:42:59+09:00, 마지막 2026-12-02T08:51:45+09:00. 원장 폐기 원가 미산출, 확인된 잠금 하한 미산출 unit·시간.
동일 패턴 반복 간격 최소 4초, 중앙값 1924초, 최대 35829초.

- `talk-64-no_checkout_in_text` 구매 관련 답변에서 결제서 전달 문구가 확인되지 않았다. [logs/talk.jsonl 64행](../logs/talk.jsonl#L64) · [logs/react.jsonl 7109행](../logs/react.jsonl#L7109)
- `talk-46-no_checkout_in_text` 구매 관련 답변에서 결제서 전달 문구가 확인되지 않았다. [logs/talk.jsonl 46행](../logs/talk.jsonl#L46) · [logs/react.jsonl 6929행](../logs/react.jsonl#L6929)
- `talk-43-no_checkout_in_text` 구매 관련 답변에서 결제서 전달 문구가 확인되지 않았다. [logs/talk.jsonl 43행](../logs/talk.jsonl#L43) · [logs/react.jsonl 6906행](../logs/react.jsonl#L6906)

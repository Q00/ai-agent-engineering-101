# 단일 inside-call 조건부 조달 계약 (candidate, 소유 plumbing)

## 흐름 (한 번의 호출)
1. 시장 모델이 `demand_conditional_restock_100`을 `execute=true`, `demand_match={obs,sku,grade,max_credits,min_life_s}`로 호출한다.
2. `candidate/recurring_trade_runtime.call_hook(tool=...)` → `conditional_call`:
   - `precheck`(기존 그대로): 부모 activation, review lease 1회, collecting 중 거부, 원장 미해결/UNKNOWN HOLD, journal 충돌, 모든 SKU의 미정산 cycle HOLD, prior 판매 증명, gas reserve. 여기에 HALT 파일이 있으면 거부가 추가된다.
   - `conditional_restock.build_ticket`(거부만 함): `demand_facts.validate_demand_match`의 quote 전 단계 검사(전송된 고객 수요 id, 정확한 SKU 문자열 `Gee21123c|Ge7c7a1f6|Gfb75cab6`, 대체 SKU 금지, prior 증명 바이트 일치, bool/NaN/음수 거부)를 거친다. grade·max_credits·min_life_s는 모두 **필수**이다(누락 → `demand_condition_required`). max_credits는 100000 credits(100 tOKRW) 이하.
   - 티켓 `evaluation/recurring-trade-100/demand_tickets/current.json`(정규 JSON 바이트, TTL 120초, O_EXCL)을 쓴다. 이 경로에 쓰기 권한을 가진 tool은 없다.
   - 공식 실행기를 호출한다. `demand_match`는 args에서 제거한다. 호출 직후 티켓을 `used_<cycle>_<sha16>.json`으로 옮긴다(1회용).
3. 실행기 계약(공식 forge에 요청한 것이며 검증 대상이다. 가정하지 않음): archive5를 원바이트 SHA로 고정하고 CRLF→LF 정규화, v8 deadline 패치, authorization 줄 뒤에 `_dc(sku,N,prior,u,total,qid,deadline)`를 삽입한다. 그 결과 native가 공식 402 응답 `b`에서 만든 `u=b['units'][0]`, `total`, `qid=b['quote']`를 티켓과 비교한 뒤(grade/expires_at/잔여수명/예산/deadline) preintent → `k.pay(b['pay'])` → `POST /api/supply {quote:qid,tx_hash}` 순서로 진행한다. 통과 시 `restock_records/demand_validation_<cycle>.json`에 {quote_id,unit,total,ticket_sha256,validated_at}를 x모드로 기록한다.
4. 결제는 `conditional_signer`가 처리한다: 서버측 cap tool==`demand_conditional_restock_100`이고 grant 시 기록된 logic.py sha가 activation의 `conditional_logic_sha256`에 있을 때만 **기존 RecurringLedger.sign/_admit**(preintent==tx, review 창당 1회, 생애 100 tOKRW all-in, quote 재사용 금지, nonce replay, UNKNOWN HOLD)으로 서명한다. conditional 모드에서 `safe_restock_100` 실결제는 거부된다. 현재 live gas guard는 새 tool 결제를 `tool_not_allowed`로 거부한다(테스트 확인).
5. SETTLED 후 `same_quote_proof`: validated_execute_quote_id == preintent quote_id == ledger paid quote_id == confirmed(result) quote_id, ticket sha, ledger confirmed+tx_hash, total 일치를 확인한다. 하나라도 다르면 HALT 파일을 쓰고, 이후 모든 티켓/precheck를 거부한다.

## activation 핀 (부모 작성; candidate load_activation이 필수로 요구)
기존 키에 더해 `conditional_sha256`(=root/conditional_restock.py)와 `conditional_logic_sha256`(비어있지 않은 SHA 목록) 두 키가 필요하다. 이 두 키가 없는 기존 activation 픽스처는 fail-closed된다(아래 3번째 실패).

## 실패 구분
- baseline 35 중 실패 2개: mutable 실데이터 fixture drift(`test_verified_sold_permanent_signed_record_allows_unpaid_quote`, `test_real_signed_sold_unit_journal_does_not_block_new_stock`). live root에서도 동일하게 실패한다.
- candidate 35 중 실패 3개: 위 2개에 더해 `test_exact_release_activation_uses_existing_init_and_preserves_cap`. 그 activation 픽스처에 새 의존 핀이 없어 candidate가 fail-closed한 것이다(신규 의존성 activation 실패이며 drift와는 별개). 원 테스트는 수정하지 않았다.

# SALE EXACT REPAIR 보고서 (미완료: INCOMPLETE)

**판정: 배포 준비 안 됨 (deploy_ready=false).** 테스트 통과는 fixture 증거일 뿐이며 준비 완료를 뜻하지 않습니다.
원본 거부 기록 `SALE_REPAIR_INDEPENDENT_REJECTION.json`은 수정하지 않았습니다. JSON 영수증: `SALE_EXACT_REPAIR_RECEIPT.json`.

## 실행 순서와 exit 코드
| 단계 | argv (cwd=D) | exit | 결과 |
|---|---|---|---|
| 기준선 BEFORE | `python -m unittest test_sell_phase test_hold_maintenance` | 0 | 65 OK (`SALE_EXACT/before_suite.txt`) |
| 회귀 테스트 RED (프로덕션 수정 전) | `python -m unittest test_sell_phase` | 1 | 18개 중 failures=1, errors=16 (`SALE_EXACT/red_before_tests.txt`) |
| AFTER 대상 테스트 | `python -m unittest -v test_sell_phase` | 0 | 19 OK |
| 영향 suite | hold_maintenance 46 / checkout_closure 20 / owner_batch 35 / hold_run_approved_sdk 10 / owner_hold 23 / parent_next_window 13 | 모두 0 | `SALE_EXACT/affected_suites.txt` |
| `PARENT_NEXT_WINDOW_RUN.py --check` | | 0 | 어떤 control도 repin하지 않음 |
| `sale_phase_deploy.py --check` (cwd=root, 읽기 전용) | | 0 | `SALE_EXACT/deploy_check.json` |
| `sale_phase_deploy.py deploy ...` (child, `--parent` 없음) | | 3 | parent_only로 거부됨 (기대 동작) |

## 결함별 결과
1. **D1 maintenance 합성 (POST 503, inner_hit 0)**: 수정됨 (fixture 기준).
   - 외부 wrapper로는 이미 설치된 503을 되돌릴 수 없어서 `hold_maintenance.py` 내부에 좁은 sale phase를 넣었습니다(`enable_sale_phase`/`disable_sale_phase`/`_sale`).
   - 이 sale phase는 `install_ready`가 참일 때만 열립니다. 요청마다 다시 확인하므로 foreign hook이 생기면 바로 닫힙니다.
   - 실제 `hm.install`을 agent_kit에 적용한 상태에서 확인한 결과:
     - 승인된 SKU/unit의 POST만 inner app까지 도달합니다(200, hit 1).
     - 같은 SKU의 held unit, supply/restock, 비화이트리스트 SKU는 503입니다.
     - `Signer.do`의 sign_jwt는 parent가 지정한 sale tool cap에만 허용되고, pay는 거부됩니다.
     - Toolbox call/run/handler는 승인된 POST 범위 안의 sale tool에만 허용됩니다.
   - 한계: inner agent_app 본문은 카운팅용 대체 app입니다. 실제 a2a 본문은 실행하지 않았습니다.
2. **D2 cert/cost**: 수정됨.
   - `owner_batch.hold_cert_problem`(maroo.verify + market 공개키)으로 서명을 검증합니다.
   - 실제 원가는 필수입니다. 레지스트리 `acquisition_wei.value_wei/credit_wei`와 정확히 같아야 합니다.
   - 예전 `0xsig`/원가 누락 fixture는 이제 admitted가 비고 active=False입니다.
   - Ge7c7a1f6은 정확한 매입 사실이 없어서 `no_exact_acquisition_facts`로 거부됩니다.
   - fixture는 ephemeral eth_account 키로 진짜 서명합니다.
3. **D3 실제 SDK checkout**: 수정됨 (fixture 기준).
   - 경로: scratch root에서 실제 owner_batch 구매 루프 → 실제 forge_runner + agent_kit.Signer(ephemeral wallet) + worker_shim FakeRPC.
   - 실제 maintenance 설치와 sale phase를 합성한 상태에서 1 unit의 checkout이 `completed`입니다. 가격은 native 7649 = admitted 7649이고, payments_sent=[] 입니다.
   - 같은 SKU의 held unit은 admit에서 `unit_mismatch_registry`, checkout에서 `inventory_unit_not_confirmed_receipt`로 거부됩니다.
   - JWT는 sha256만 저장했습니다.
   - **미해결**: 직접 owner one-off 경로(`cc.run_toolbox`)는 hold_maintenance만으로는 차단되지 않습니다. maintenance만 켠 호출이 unit을 예약했습니다(`unit_reserved` 관측). 공개 경로의 차단은 agent_app POST와 Toolbox입니다.
4. **D4 실제 runtime 재고/가격**: **미해결.**
   - 읽기 전용 getter(`batch_capture.probe_inventory`와 같은 GET `127.0.0.1:18840/api/inventory`)가 **HTTP 404**를 반환했습니다. 그래서 현재 실제 판매 가능 수량은 **0 (검증 불가)** 입니다.
   - **실제 구매가 필요합니다.** market 서명 cert와 정확한 매입 사실이 있는 unit이 있어야 합니다.
   - reader 상태는 mode=active, prices={} 입니다. proposal generated_at 1795799991 + TTL 3600으로 **만료**되었습니다.
   - 레지스트리 Gfb75cab6 9900 ≠ proposal 7523 입니다. `admit`은 `registry_reader_price_mismatch`와 `price_ttl_expired`로 거부합니다.
   - 가격 출처는 market AI native reader 하나뿐입니다. 사람이 가격을 수정하거나 timestamp를 굴리지 않습니다.
   - native fixture full-stack 증거는 D3에 따로 있습니다.

## 변경 경로 (source manifest before/after: `SALE_EXACT/source_manifest_{before,after}.json`, diff: `SALE_EXACT/*.diff`)
- `sell_phase.py`: cert 검증, 정확한 원가, registry==reader 바인딩, TTL, `post_skus`, `SaleGate`, `enable_sale_phase`.
- `hold_maintenance.py`: 좁은 sale phase 추가. 소스 sha가 바뀌었으므로 **parent 재승인이 필요**합니다.
- `test_sell_phase.py`: 재작성.
- 신규 `sale_phase_deploy.py`: parent 전용 helper.
- `SALE_EXACT/`: 증거와 one-shot patch 스크립트.

root 파일, SDK, frozen 레이어, authority/nonce old100, root 스크립트 pin은 변경하지 않았습니다.

## 재시작 요구사항 (parent 전용)
1. 바뀐 `hold_maintenance.py`에 대해 parent가 make_approval로 다시 승인합니다. 재승인이 없으면 install이 거부되어 maintenance가 계속 유지됩니다.
2. root launcher에서 `hold_maintenance.install` 바로 다음에 `sale_phase_deploy.activate_from_file(agent_kit, ROOT)`를 호출합니다. root 전환은 parent만 합니다.
3. 새 market AI 가격 proposal(TTL 이내)이 필요하고, registry 가격이 reader 가격과 같아야 합니다.
4. 실제 매입 unit이 재고에 있어야 합니다.

## Parent 명령 (독립 수용 후에만)
- 점검: `.venv/Scripts/python.exe evaluation/recurring-trade-100/OWNER_BATCH_1575881874717548565/sale_phase_deploy.py --check`
- 1 unit 배포: `... sale_phase_deploy.py deploy --approval <parent 승인 1-SKU sell_phase 승인 JSON> --parent`
  - nonce를 소비하고 `SALE_PHASE_ACTIVATION.json`을 기록합니다. 재시작은 하지 않습니다.
- 롤백: `... sale_phase_deploy.py rollback --parent`

## 실행하지 않은 것
- 프로덕션 배포와 재시작
- maintenance 해제
- live quote/pay/JWT
- actor stop/start
- cron
- 프로덕션 DB 복제
- control repin

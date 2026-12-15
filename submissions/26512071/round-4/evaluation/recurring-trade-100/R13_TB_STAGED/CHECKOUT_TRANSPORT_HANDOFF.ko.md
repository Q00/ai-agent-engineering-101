# checkout → transport child 연계 (미승인, 실행 연결 금지)

현재 결론: `BLOCKED_NOT_CHECKOUT_CLOSED`. 새 private adapter의 실제 native 가격→SDK sandbox→동일 JWT retry 양성은 확인했지만 exact confirmed-unit 결합과 caller-SKU-free 계약이 깨졌다. 아래 함수를 실제 구매 readiness에 아직 연결하지 말 것. 원본 owner_batch/native_transport/batch_capture/CLI는 수정하지 않았다.

## 정확한 import 및 signature
BATCH 디렉터리를 sys.path에 추가한 뒤 `import checkout_closure as checkout`.

```python
checkout.inspect_pre_purchase(sku, *, root=ROOT, db_path=None)
checkout.confirmed_apply(sku, snapshot, *, root, db_path, now,
                         market_address, shop='kimchyoungman', ledger_rows=())
```

- `inspect_pre_purchase`: read-only. confirmed outcome이나 기존 재고 unit을 요구하지 않는다. 기존 generic 3SKU는 원본 source/registry/journal/permission 및 가격 reader를 확인한다. 새 SKU는 같은 DB amendment/decision을 필요로 한다. 반품/결제/가격 발행을 하지 않는다. 결과 dict의 `ready`를 확인하되 현재 새 SKU 전체 준비 완료 증거로 사용하지 말 것.
- 4known 결과: Ge7c7a1f6/Gee21123c/Gfb75cab6 = pre-purchase true. G02f9f99c = 별도 kimchi route로 false; generic@6의 hard exclusion을 그대로 보존했다. 재고가 있거나 실제 첫 구매 가능하다는 뜻은 아니다.
- `confirmed_apply`: `batch_units` signed + `batch_outcomes` confirmed + tx_hash==signed_hash 이후에만 호출 가능. snapshot은 `{fetched_at: epoch, units:[실제 공식 inventory 행]}`. cert nested object를 원문 그대로 전달. 현재 실제 ROOT는 무조건 거절한다. 격리 사본에만 cost/native proposal/registry/journal 및 exact 새 bounds closure의 `accepted:false,generation_only:true` snapshot activation을 쓴다.
- market_address는 `checkout.market_address(ROOT)`의 기존 공식 응답 기록에서 읽는다. 실제 cert 테스트는 그 주소로 maroo.verify + market_kit.canon을 이용해 검증했다. fixture는 임시 시장 키만 사용한다. shop은 원본 certificate shop에 결합한다.
- 가격은 `native_price(root, snapshot, now, ledger_rows=())`의 변경 없는 nativev4 반환값이다. fixture에서도 미리 native preview를 실행하고 그 정수와 decision.resale_credits를 정확히 join한다. 12000을 임의로 선택하지 않는다. native는 근거별로 달라지며 이번 fixture 반환값은 7649였다.

## 수정 전 필수 차단 사유
1. **확정 unit 불일치 허용**: confirmed unit `u-close0001aa`인데 fresh snapshot의 같은 SKU/원가/이름/등급이며 유효한 다른 cert unit `u-wrong0002bb`를 넣어도 applied:true. `CHECKOUT_PARENT_ADVERSARIAL_RESULT.json` 참조. single-unit 분기에서도 outcome facts.unit과 정확히 같아야 한다.
2. **caller SKU 여전히 필요**: `run_owner_oneoff(root, db_path, task_id, data, *, workdir, signer, shop_address, inventory_path)`에 data={'qty':1}만 주면 invalid_sku. DB가 선택한 SKU를 server-owned 인자로 주입하고 caller SKU/path/permission을 받지 않도록 수정해야 한다. 현재 test 양성은 data.sku를 제공했다.
3. **원자성 불충분**: 여러 파일에 순차 os.replace와 exception rollback, 별도 adapter lock뿐이다. 프로세스 강제 종료·기존 writer와의 동시성에 대한 cross-file 원자 staging/publish proof가 없다. parent 승인 flip만 하면 안전하다고 해석하면 안 된다.
4. 새 permission 추가는 하나의 DB-confirmed 신규 SKU의 journal/tmp/lock 3경로뿐이고 원본 logic SHA 동일/원본 permission 불변을 SDK sandbox로 확인했다. 하지만 아직 owner-only execution approval gate/DB path 고정 transport가 없으므로 공개 서비스에 노출 금지. 공식 forge 성공/새 generation budget으로 표현 금지.
5. 테스트 11개 중 10개 통과, 1개는 원가이하 입력을 upstream quote gate가 더 일찍 거절한 탓에 잘못된 post-confirm 기대가 실패했다. 원가이하 허용 버그는 아니지만 전체 suite green은 아니다. 원본 bridge+owner_batch 56개 통과.

## 부모가 바로 재현할 명령 (사본/fixture만)
CWD = 이 BATCH 디렉터리.

```bash
../../../.venv/Scripts/python.exe -B -m unittest test_checkout_closure -v
../../../.venv/Scripts/python.exe -B -m unittest test_checkout_bridge test_owner_batch -v
../../../.venv/Scripts/python.exe -B parent_checkout_closure_probe.py
```

첫 명령은 현재 exit1, 둘째 exit0. 셋째 exit0은 probe가 결과를 기록했다는 뜻이며 JSON의 acceptance_pass 두 개는 모두 false다. 실제 pay/quote/publish/JWT/live-write 명령은 제공하지 않는다. 문제 수정과 parent 독립 승인 전 새 SKU 선택 보류.

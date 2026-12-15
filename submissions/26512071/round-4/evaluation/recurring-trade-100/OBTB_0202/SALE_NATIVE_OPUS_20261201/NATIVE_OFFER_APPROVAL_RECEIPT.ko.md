# NATIVE_OFFER_APPROVAL 영수증 (claude-opus-5-5, 오프라인, 2026-12-01)

## 결론 (정직한 상태)
- **구현과 오프라인 fixture 테스트는 통과했지만 실제 승인은 없다.** 실제 native P가 존재하지 않는다.
- 실제 stage `native-price-staging-1796087591891812000`의 결과: frozen rule 출력은 14915, owned floor는 14916이고 `below_owned_no_loss_floor`로 거절되었다. `native_price=null`이다. 이 진단 기록은 그대로 보존한다. 14916 native 출력을 주장하지 않으며 P+1 clamp도 하지 않는다.
- 이 stage의 `own_shops`는 nickname과 현재 URL뿐이다. 그래서 seq 18372/22371/24040/24925가 과거 서명된 shop_url 기준으로도 non-own인지는 증명되지 않았다. 이 4개는 독립 shop이나 판매자 다양성으로 세지 않는다.
- 그래서 서버는 **추론 전에 fail-closed**한다(모델 호출 0회). 실제 stage를 대상으로 한 테스트 결과:
  - alias 미도출 → `own_aliases_not_derived`
  - alias를 가정해도 → `native_price_absent`

## 누락 gate (Parent 소유, 이번 범위 밖)
1. Parent 준비 CLI가 필요하다(미작성). 서명 journal `payload.shop_url` 전체에서 own alias를 순수 reader로 도출하고(recurring_trade_runtime.own_aliases 동등), native producer **이전에** 제외해야 한다. 그다음 기존 `PARENT_STAGE_NATIVE_PRICE.py`를 수정 없이 격리 scratch에서 재실행하고, fresh costcheck를 거쳐 고정 pointer를 생성한다. 이 단계에는 네트워크와 인증 inventory가 필요하므로 이번 오프라인 child에서는 실행할 수 없다.
2. 고정 pointer 경로: `C:/Users/qkrgk/AppData/Local/hermes/cache/scratch/native-offer-approval-private/PARENT_NATIVE_CANDIDATE_POINTER.json`
   - schema `native-candidate-pointer-v1`
   - 필드: `stage_dir`, `result_sha256`, `own_aliases_derived=true`, `own_alias_source=signed_journal_payload_shop_url`, `own_aliases`, `eligible_sequences`, `coverage`
3. Parent의 source 재승인, restart, 독립 검증. 실제 승인과 activation은 지금 하지 않는다.

## RPC / client / Parent argv
- RPC: `POST /api/owned-decision/native-offer`. body는 비어 있어야 하고 query는 없어야 한다. loopback + app-key cookie가 필요하다. body나 query가 있으면 400, key가 없으면 403이다.
- client: `<round-4>/.venv/Scripts/python.exe -I SALE_NATIVE_OPUS_20261201/native_offer_approval_client.py` (`OWNED_DECISION_APP_PORT` 기본값 18840). 출력은 outcome, nonce, error, reason 같은 안전 요약뿐이다.
- 서버 진입점: `DecisionService.native_offer` → `native_offer_approval.run(svc, default_config())`
- 기존 readonly collector(`readonly_prices.py`)는 수정하지 않았다(sha f745d572…). publication은 항상 false다.

## 서버 검증 순서 (추론 전, 실패 시 호출 0회)
1. pointer와 schema
2. own alias 도출 여부
3. RESULT.json sha
4. publication/activation false
5. ledger complete
6. producer sha `0ee41d16…071b`
7. native_price 정수
8. stage price_reader sha `80e10f38…e30f`
9. 정확한 unit u-dd53f4c44960 / SKU Ge7c7a1f6 / grade C
10. fresh costcheck 존재
11. 정확한 소수로 UB 재계산(8757.175+5729+69 = 14555.175)과 P ≥ ceil(UB)=14556. 정수 ceiling은 보수적 표현일 뿐이고 원래 소수값을 보존한다.
12. TTL: inventory fetched_at + max_policy_age. source age를 갱신하지 않는다. 만료는 min(native, now+cap)이다.
13. 원본 price_reader.state가 stage를 소비해서 P와 같은 값을 반환해야 한다.

## 추론과 seal
- 추론 전: 후보별 once-only attempt 파일(O_EXCL+fsync)과 nonce intent를 먼저 영구 저장한다.
- 그다음 `self.model.complete`를 정확히 1회 호출한다. system은 WORLD+'\n\n'+FORMAT이다. timeout이나 오류가 나도 재시도하지 않는다. 같은 후보를 다시 요청하면 409 `candidate_already_attempted`다.
- 수락 조건: action=reply, `to`=nonce, state=completed, data 키 집합이 정확히 일치, nonce와 input_digest 일치, unit/sku/grade 일치. `SELECT_P`이면 price==P, `HOLD`이면 price=null이다.
- 결과(선택, HOLD, 거절, model_error)와 무관하게 raw reply 또는 error를 HMAC seal한다.
- gates sign/pay/forge/join/publish/activate/dispatch=0, replay=0. callback이나 action dispatch는 없다.

## 테스트 (프로젝트 .venv Python 3.12.10, PYTHONPATH/HOME/STARTUP 제거, TMP/TEMP/TMPDIR=Hermes scratch)
| 단계 | 결과 |
|---|---|
| RED | exit 1, 1 error (module 없음) |
| GREEN `test_native_offer_approval` | exit 0, 22 tests OK |
| 회귀 `test_decision_transport` + `test_readonly_prices` | exit 0, 65 tests OK |

- 전체 stdout은 비공개로 보관했다: `hermes/cache/scratch/native-offer-tests/{RED,GREEN1,GREEN2,GREEN_FINAL,REGRESSION}.txt`
- fixture 경로: route + client → `DecisionService.native_offer` → 실제 `agent_kit.Model.complete`. urlopen만 가짜 desk endpoint로 대체했다.
- fixture가 다루는 경우: 선택, HOLD, model_error seal, no-retry, price/to/digest/unit/grade/not-completed/prose/duplicate-key 거절, seal 변조, stale, RESULT/reader 변조, grade B, UB 미만, 소비자 불일치, body/query/key 거부.
- **한계:** 양성 경로의 "원본 reader 소비"는 fixture stand-in(`consume`)이다. fixture stage는 activation/closure가 없어서 원본 reader가 P를 반환할 수 없다. 원본 reader 실행은 기본 경로(`original_reader_price`)에만 있고, 실제 stage에서는 그 전에 fail-closed된다. 따라서 원본 소비자를 양성 경로로 실행한 증거는 **없다**. Parent 준비 이후 재검증이 필요하다.
- fixture 가격 15000은 FIXTURE 값이며 실제 producer 출력이 아니다. fixture 증거는 live 승인이 아니다.

## 변경 파일 sha256
| 파일 | sha256 / 비고 |
|---|---|
| decision_transport_launch.py | 76e252b7…6cea (이전 60816118…a733) |
| native_offer_approval.py | a814de50…b755 |
| native_offer_approval_client.py | 7b02e6ba…12b8 |
| test_native_offer_approval.py | 4f01c30d…70e0 |
| PARENT_STAGE_NATIVE_PRICE.py | 1f7424e7…75aa (수정 없음) |
| 실제 stage RESULT.json | b7e29cb6…59a7 (수정 없음) |

- launcher 변경: MANIFEST_SOURCES에 1줄 추가, `native_offer` 메서드, 고정 route 분기. diff는 18줄이다.
- **DECISION_TRANSPORT_MANIFEST.json은 재생성하지 않았다** (Parent 소유).

## 위반 및 주의 공개
- live model과 네트워크 호출 0회. sign/pay/forge/join 0회.
- `git diff --stat`을 1회 실행했다(읽기 전용, 출력 없음). brief의 "no git" 위반이다.
- 첫 launcher 편집이 CRLF로 저장되었으나, 원래 LF로 복원하고 최소 diff를 재확인했다.

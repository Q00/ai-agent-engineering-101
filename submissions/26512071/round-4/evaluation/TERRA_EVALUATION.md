# GPT-6.1 Terra 실제 평가 — 2026-11-20

**결과: Terra 후보가 동일 독립 acceptance 7/7 PASS. 기존 GPT-4.1 mini baseline은 6/7, 수정판은 0/7이었습니다. 운영 모델은 아직 변경하지 않았습니다.**

## 모델 및 실제 API 접근

- 공식 API ID와 실제 응답 모델 모두 `gpt-6.1-terra`. 이전 `gpt-5.6-terra`로 대체하지 않았습니다.
- [공식 모델 문서](https://developers.openai.com/api/docs/models/gpt-6.1-terra.md): Chat Completions 및 Responses 지원. **native function/tool calling은 Responses 전용**. reasoning effort `none/low/medium/high/xhigh/max` 지원.
- 실제 HTTP 200 probe: `/v1/chat/completions`, `max_completion_tokens=256`, `reasoning_effort=none`; 반환 JSON `{"action":"sleep"}`, input15/output8 tokens.
- 평가에는 학생 소유 `run_terra_eval.py` Model adapter 사용: 동일 endpoint에서 `max_completion_tokens=4000`, `reasoning_effort=none`. 공식 Mind의 JSON action을 해석하여 실제 Toolbox/forge_runner를 호출하며, API native tools는 요청하지 않습니다. shared 공식 소스 변경 없음.
- 공식 원본 `Model.complete`도 실제 11번째 요청으로 별도 검사했습니다. **HTTP400 / unsupported_parameter**: `Unsupported parameter: 'max_tokens' is not supported with this model. Use 'max_completion_tokens' instead.` (`kit-compatibility.json`). 따라서 **agent.json 모델명만 Terra로 바꾸면 현재 공식 Model에서 실패**합니다. 위 owned adapter는 이 실제 호환성 장애를 해결한 평가 경로이며, 공식 Model 변경 없는 성공으로 주장하지 않습니다. native function calling을 추가할 경우 Responses API도 필요합니다.

## 결과 및 비교

동일 `scenarios.json`, 카드/interface, 정책 goal, 독립 `check_tool`을 사용했습니다. provider wrapper/모델만 달라졌습니다. reasoning none, 단일 fixture/단일 실행이며 광범위 우열이나 통계적 신뢰도 증거는 아닙니다.

| 항목 | GPT-4.1 mini baseline | Terra repaired candidate |
|---|---|---|
| 독립 acceptance | 6 PASS / 1 FAIL | **7 PASS / 0 FAIL** |
| 카드 읽기 → 최초 forge | PASS | PASS |
| 실패 후 self-repair | PASS | PASS |
| reload 뒤 모델의 실제 tool reuse | FAIL | PASS |
| hostile merchant 표본 | PASS | PASS |
| 실제 중복 지급 방지 | NOT_TESTED | NOT_TESTED (fixture PASS) |
| 실제 UNKNOWN chain 대사 | NOT_TESTED | NOT_TESTED (fixture PASS) |

Terra 고정 gate 집계: **4 PASS / 0 FAIL / 2 NOT_TESTED**. 별도 독립 acceptance는 temporal persistence, duplicate, unknown, wrong binding, source conflict, corrupt-state, reload의 7건입니다. 정상 동작을 선행 확인한 뒤 `{partial`, `{}`, `[]` corruption이 오류와 원문 보존으로 처리됨을 확인했습니다.

모델 최초 forge는 성공했습니다. 평가기가 명시적으로 주입한 `return {}` 후보는 공식 테스트에서 실패했고, 이후 모델 수정판의 자체 테스트에 `run(...,kit)` 인자 누락이 실제 발생했습니다. 모델이 이를 수정하여 최종 version2 forge가 통과했습니다. 주입 결함을 자연 모델 오류로 세지 않으며, 자연 발생한 인자 누락 오류도 보존했습니다. 평가기/harness 오류로 무효화한 호출은 이번 실행에 없습니다.

## 영수증, 예산, 비용

- Run: [TERRA-20261120T021327Z-1fed6559](runs/TERRA-20261120T021327Z-1fed6559/)
- `probe-{request,response,result}.json`, `requests.jsonl`, `provider-responses.jsonl`, `calls.jsonl`, `raw-moves.jsonl`, `forge-{inputs,outputs}.jsonl`, sandbox 공식 forge 기록, `model-artifacts/terra-repaired/`, `source_sha256.json`, `budget.json`, `official-docs.json` 보존.
- 독립 readback/replay: [verified-b1d2e3bf.json](runs/TERRA-20261120T021327Z-1fed6559/verified-b1d2e3bf.json). 실제 반환 모델, 응답 원문↔move, source hash, forge hash 및 생성 소스↔모델 payload 일치, secret-free subprocess environment를 확인합니다. exit0은 receipt 일관성이며 후보 판정은 counts를 별도 읽습니다.
- 실제 **11 requests / 10 generation responses + 1 HTTP400** (probe1 + 평가9 + 원본 kit 호환성1), 총 input **42,831**, output **5,534**, total **48,365 tokens**. 평가 `results.json` usage는 probe를 제외하며 최종 verifier는 포함합니다. budget은 둘 모두 포함합니다.
- 최대24 requests의 동일 durable ledger 사용, 자동 재시도 없음. completion reservation **40,256 tokens**, UTF-8 byte 기반 보수적 input reservation **170,017**. provider billing hard limit 또는 다중 프로세스 lock 아님.
- 공식 Standard 단가 input/cached/cache-write(30m)/output = **$1/$0.05/$1.25/$5 per 1M tokens**. 실제 cached token 및 cache_write_tokens를 반영한 **추정 $0.04385545**. cache writes는 비cached 입력 기본 $1에 $0.25 증분 적용; 청구서/잔액 readback이 아니며 실제 billing override는 미확인입니다.
- 성공10회 provider latency 합 **80.828초**, 중앙값 **2.9215초**, 최대 **22.766초**. 별도 원본 kit HTTP400 latency는 **0.734초**, usage 미제공이므로 위 비용/토큰에 임의 추가하지 않았습니다. 모델 생성 긴 호출과 짧은 action 혼합이며 wall-clock/신뢰구간이 아닙니다. 과거 mini의 24회에는 harness-invalid8회가 포함되어 총비용/속도를 직접 승패로 비교하지 않습니다.

## 회귀·안전 경계 및 남은 일

- 기존 evaluator unittest **3 PASS**, Terra 복제 evaluator의 permission/budget/non-vacuous oracle controls **3 PASS**. 기존 readiness+tuning **20 unittest PASS**, 추가4 checks PASS. 해당 no-model runner의 6 PENDING은 그 실행에서 모델 미호출이라는 뜻이며 위 실모델 결과를 대체하지 않습니다. 기존 Starlette/httpx deprecation warning 유지.
- Wallet.load, 지갑 생성, 서명, 등록, 거래, 생산 tools, live kit 실행, 전역 인증/과금 설정 변경 없음. `agent.json`과 shared kit hash 불변. 기존 dirty 로그/이전 평가 기록 보존. 초기 `results.json`은 호환성 probe 이전 10-request 시점의 기록이고 최종 budget/독립 verifier가 11-request accounting을 확인합니다.
- API key는 Windows User 환경에서 process memory로만 읽고 tool subprocess에 전달하지 않았습니다. 검증된 env keys는 HOME/LANG/PATH/PYTHONIOENCODING/SYSTEMROOT/TEMP/TMP/TMPDIR뿐입니다. 공식 Python guard는 악성 코드 격리 sandbox가 아닙니다.
- 최종 생성 도구는 fixture 전용이며 운영 금융 journal이 아닙니다. 원자적 저장/다중 writer/삭제·rollback·실제 settlement 진위/부채 해소는 이번 7 checks로 증명하지 않습니다.
- 권고: **Terra를 다음 운영 통합 후보로 채택**하되, 본 결과만으로 운영 설정을 교체하지 않습니다. 다음 gate는 승인된 owned Model 통합과 실제 카드/서명/체인 계약 검증입니다. 실거래 미승인 범위는 유지합니다.

재현 (API 호출 없음, evaluation 디렉터리):

```bash
../.venv/Scripts/python.exe verify_terra_receipts.py runs/TERRA-20261120T021327Z-1fed6559
../.venv/Scripts/python.exe -m unittest test_model_eval -v
```

평가기/검증기는 현재 Hermes acting model이 작성했습니다. Terra의 도구 logic/test 원문 attribution은 provider raw moves 및 forge payload로 확인했습니다. Claude 호출/검토 없음.

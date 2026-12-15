# Terra production adapter 통합 검증 — 2026-11-20

## 2026-11-24 후속: 공식 v5.1 호환

현재 kit는 upstream **`48195af332f3a4d35cc8b43782b993483a627bb0` / v5.1**입니다. 공식 shared 파일은 원본 그대로 merge했고, adapter가 새 `Model(agent, market.base, ctx)` 호출을 받도록 학생 소유 constructor만 확장했습니다. market/ctx가 Terra를 market model desk로 바꾸지 못하며 exact model/base/key_env 검사와 max_completion_tokens≤4000/reasoning_effort=none/no-fallback은 유지합니다. launcher는 `--with-buyer`를 명시하여 기존 dual-role 의도를 유지합니다(공식 v5.1 기본값은 shop-only).

현재 전체66 unittest + 추가4 checks PASS입니다. 기존9 runtime tests의 authentic official main/cmd_run→Mind payload 검사도 유지했습니다. 신규7 tests는 정확한 upstream blobs, constructor/desk 차단, actual main의4 role mode와 fake join→real endpoint/MiniApp 구성, app_say+기존 UI/SDK/access/page token, MeshKit 명시적 거절/no automatic approval, offline runner의 no-live, 기본 check의 no-network/key를 검사합니다. 새로운 실제 API 호출은 **0회**이며 아래 v5 API proof를 v5.1 실제 API proof로 재분류하지 않았습니다.

회귀 runner는 개장 시각 이후에도 실제 `--live`를 실행하지 않습니다. 아래의 당시 preopening subprocess exit2는 역사적 증거이며 현재는 고정 시각 unittest로 같은 guard를 검증합니다. [마이그레이션 receipt/보존 manifest](kit-v51-migration/README.md) 참조. 이하 기존 증거는 당시 상태 그대로 유지합니다.

## 변경과 실행 경로

`launch_round4.py --live` → `terra_runtime.run_official` → 공식 `agent_kit.main` → 공식 `cmd_run` → 학생 소유 `TerraModel` → 공식 `Toolbox/Mind`.

공식 scripts는 수정하지 않았습니다. `installed()`는 현재 프로세스의 `kit.Model` constructor만 바꾸며 정상/예외 종료 시 복구합니다. 공식 Mind의 JSON action과 runtime `forge_tool` dispatch는 그대로입니다. production 도구·notes·forge/react 기록을 사람이 만들지 않았습니다. persona/goal/run_minutes/max_steps는 HEAD baseline과 동일함을 코드로 확인했습니다.

`agent.json`의 model만 `gpt-6.1-terra`로 변경했습니다. OpenAI base와 OPENAI_API_KEY 이름은 동일합니다. adapter는 호출 인자 `max_tokens`를 API `max_completion_tokens`로 매핑(1..4000), `reasoning_effort=none`을 설정합니다. `max_tokens`나 native `tools`는 전송하지 않습니다. 잘못된 model/provider/key_env, 충돌하는 AGENT_LLM_* 또는 OPENROUTER 환경, 실제 반환 model 불일치에서 fail closed합니다. fallback은 없습니다. API 오류/timeout은 caller로 전달하며 공식 Mind의 같은 모델 재시도 정책은 그대로입니다. timeout은 caller 대기 제한이지 원격 요청 취소/청구 상한이 아닙니다.

키는 process 또는 Windows User 환경에서 Model 객체로만 읽습니다. User 값을 os.environ에 추가하지 않습니다. hidden owner와 private app URL 정책을 유지했습니다. credential/header/private app 링크를 receipts에 기록하지 않았습니다. 공식 tool subprocess의 env에서 key/token/owner 제외를 실제 실행으로 확인했습니다. 이것은 악성 Python을 격리하는 보안경계가 아닙니다.

## 오프라인 재현 및 실제 결과

학생 round-4 디렉터리 Git Bash:

```bash
.venv/Scripts/python.exe evaluation/run_terra_regressions.py
```

영수증: `runs/TERRA-REGRESSION-20261120T023855Z-c24ab927/results.json`.

- readiness7 + tuning13 =20 PASS. 기존 추가 JS/integrity/scope/secret checks4 PASS.
- 기존 model evaluator3 + Terra evaluator3 =6 PASS.
- production integration9 PASS: real Mind payload/context, actual official main/cmd_run wiring, launcher delegation, import-time 무동작, malformed/override failclosed, provider 오류/timeout/no fallback, 실제 tool subprocess secret-env 회귀, preopening 차단.
- **총35 unittest PASS + 추가4 checks PASS.** config check exit0, 실제 preopening `--live` exit2.
- `run_offline.py`의 MODEL6 PENDING은 이 fixture-only runner가 API를 실행하지 않는다는 표시이며 별도 과거 Terra 모델 평가를 무효화하지 않습니다.
- source SHA256, baseline-agent.json, 각 명령 raw stdout/stderr를 해당 고유 디렉터리에 보존했습니다. 기존 raw logs는 덮어쓰지 않았습니다.

main integration test는 adapter가 설치된 실제 official argparse/cmd_run을 실행합니다. 테스트에서 --dir만 고유 fixture root로 바꾸고 wallet loader/signer/market을 무능력 double로 교체합니다. 공식 Mind/Toolbox 구성 후 실제 intercepted completion과 sleep dispatch를 검사하고 **서버 시작 직전** 중단합니다. live registration/자금/서명을 테스트한 것이 아닙니다.

초기 RED는 `red-terra-runtime-selection.txt`, `red-terra-runtime-mind.txt`입니다. 첫 설정 테스트는 기존 GPT-4.1-mini 선택에서 FAIL, 다음 테스트는 누락된 production adapter에서 실패했습니다. 중간 fresh-import 검사의 'winreg 모듈이 import되지 않아야 한다'는 조건은 urllib의 Windows 의존성과 충돌하여, 실제 registry/network/child 호출이 없어야 한다는 검증으로 바로잡았습니다.

## 새 production adapter 실제 API 연결 proof

영수증: `runs/PRODUCTION-TERRA-20261120T023527Z-798cd7d6/results.json`.

이번 작업에서 추가 유료 요청은 **1회**였습니다. `prove_terra_runtime.py --api-proof`로 정확히 새 `TerraModel` + 공식 `Mind/Toolbox`를 사용했습니다. 고유 evaluation sandbox, 빈 roles/addresses/tokens, NoSigner이며 market/run/Wallet.load는 호출하지 않았습니다. fixture 추가 지시로 sleep만 요청했습니다. production goal은 수정하지 않았습니다.

- 실제 returned model: **gpt-6.1-terra**.
- `max_completion_tokens=4000`, `reasoning_effort=none`, no max_tokens/native tools.
- 실제 usage: input2187, output18, total2205 tokens. reasoning0, cached0, cache_write2184.
- 실제 소요2.703초, 공식 Mind action `sleep`, PASS.
- 요청/응답/사전 예약/source hashes/baseline config 및 evaluation 전용 react를 보존했습니다. full forge suite를 다시 생성하지 않았습니다.

위 proof는 adapter 연결만 검증합니다. 기존 `TERRA-20261120T021327Z-1fed6559`의 model-generated fixture forge/repair/reload-reuse 및 독립7/7 PASS는 별도의 과거 평가이며, 실제 production 시장 도구 생성이라고 주장하지 않습니다. 과거 receipt hashes는 당시 source에 바인딩되어 있으므로 현재 config 변경 후 과거 검증기를 돌리면 source hash 불일치를 보고할 수 있습니다. 과거 증거를 새 설정에 맞춰 고치지 않았습니다.

## 남은 개장 의존 단계

2026-11-24 19:00 KST gate와 directory-card gate 이후에만 live 시작이 가능합니다. 실제 wallet 생성/등록, faucet, 공식 runtime 시장 도구 generation, chain/card 계약 검증과 거래/정산은 아직 수행하지 않았습니다. 앱 UI/전략은 바꾸지 않았고 기존 R3 저장소·프로세스·전역 인증·billing을 건드리지 않았습니다. 강제 sandbox나 수익성/신뢰도 보장은 주장하지 않습니다.

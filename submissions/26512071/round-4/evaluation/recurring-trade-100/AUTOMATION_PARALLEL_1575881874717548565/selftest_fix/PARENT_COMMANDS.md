# SDK forge self-test 수정 인계 (미배포)

기존 source_transport launcher는 SHA30184250b5f8c64e4b6cff59e5ccd5442b49913130da050f7ebd1b6eaea7bfa0 그대로다. 새 namespace launcher는 원 모듈을 import한 뒤 실제 function globals의 TEMPLATE/REQUEST/MARKER_FILE만 selftest_fix/로 지정한다. runpy 반환 dict만 수정하는 방식이 아니다.

## 실제 검증
- candidate/market_runtime.py: 2d173e858b8e4803e5958d93e6e6ca67c442b27fca7d69488a109d944e300840 → 0ebc5d3e9a53a372c787bf9b13e548debcf1e0b2b51773b57ee38f894736d6d8.
- 실제 SDK.forge → Gated/Desk/TestIsolated/Memory/SDK.run(args=None) → 실제 forge_runner 성공. dummy는 ok=True/echo를 반환한다. HOLD도구 또는 재입고 사업도구 성공으로 주장하지 않는다.
- 새 4건, 기존 reader9/wiring14/gate6 통과; source 최종 compile/hash검증 통과. NATIVE_POSITIVE_PROOF.json에 실제 grant trusted_test=True, pay의 실제 SDK.do(testing=True) zero-hash 반환, sign/sign_jwt 거절, 재무 intent0.
- 원 SDK/root Python baseline/범위guard/기존nonce·승인·실제generation counters 미변경. 공식요청/actor중지·reload/realpay/JWT/cron 없음.
- Opus claude-opus-5-5 max-turns6/$1.50, 실제 $0.5646852. 프로세스는 error_max_turns(exit1, CLI reported num_turns7)이지만 저장된 구현을 Hermes가 독립검증. 추가 Opus 회차 없음. 테스트 API·관측보강은 Hermes 편집으로 receipt에 구분.

## 원 실패 증거
ORIGINAL_FAILED_FORGE_EVIDENCE.json: live/original/completion.json SHA104245f9d9b6c3528e21acba218ae03fc260c39fd208a1718753f19b8cb5e9d7, result={test:failed,error:scope_precheck:args_malformed,trace:null,printed:null}, installed 세파일 SHA null.
공식 react.jsonl 2416번행은 해당 original 실패; 2417은 correction_requires_parent_admission 거절. logger는 logic/test를 300자+...로 잘랐음(각303자). 원 전체 실패 소스는 SDK가 .new-name을 지워 회복불가; preview를 원 전체소스로 부르지 말 것. admission의 full logic SHA는 bb943d779f7379fa24badd0b2af530e6caa4d095eee8f5cd4cb393be0ae874cc.

## 부모 정확명령 (Bash; 여기서는 --run 실행 안 함)
```
cd 'C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4'
PY='C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4/.venv/Scripts/python.exe'
ST='evaluation/recurring-trade-100/SCOPE_EXPANSION_1575830041672032368'
"$PY" "$ST/selftest_fix/launch_selftest_fix.py" --preflight
"$PY" "$ST/selftest_fix/finalize_evidence.py"
```
부모가 독립검토 후 새 accepted=false template을 별도 selftest_fix/PARENT_ACCEPTED.json에 복사하여 accepted만 true로 변경하고, 기존 절차로 원 completion SHA에 묶인 **정정 admission**을 발급하고 정확한 actor만 교체한다. 원 original은 COMPLETED, correction은 OPEN/not-admitted 유지 중이다. 실행승인은 false 유지하며 사업도구 검증 전에 run acceptance/재무activation/새자금승인을 발급하지 않는다.

교체 actor launch 명령 (parent only; 기존 actor와 동시 기동하지 말 것):
```
env PYTHONPATH='C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4;C:/Users/qkrgk/Projects/agent-course-round4/scripts/round4' PYTHONNOUSERSITE=1 "$PY" -s "$ST/selftest_fix/launch_selftest_fix.py" --run --parent-accepted "$ST/selftest_fix/PARENT_ACCEPTED.json"
```
이것은 actor launch이고 공식요청 전송명령이 아니다. fresh actor의 MRO/candidateSHA/동일public endpoint를 확인한 뒤 부모만 selftest_fix/GENERATION_REQUEST.txt의 정확한 텍스트로 기존 인증된 operator 경로에 한 번 요청한다. 이 helper에는 공식요청 보내기/actor종료/admission발급이 없다. 남은 정정슬롯1회만 사용하며 original/new namespace로 generation counter를 새로 만들지 않는다. 원110건은 새 SDK 양성으로 재명명하지 않는다.

현재 actor는 이전 candidate를 메모리에 보유한다. SOURCE_VERIFIED_PARENT_ACTIVATION_PENDING이며 배포성공 또는 공식 사업도구 성공이 아니다.

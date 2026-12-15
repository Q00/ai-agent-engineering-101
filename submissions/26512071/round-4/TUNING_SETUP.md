# Round4 튜닝 준비 — 검증 범위

> **2026-11-24 kit v5.1:** 공식 upstream `48195af332f3a4d35cc8b43782b993483a627bb0`를 history 보존 merge했습니다. 현재 전체 **66 unittest + 추가4 checks PASS** (기존59 유지 + v5.1 controls7). 실제 공식 main/cmd_run/Model/Toolbox/Mind 및 MiniApp startup을 무능력 fixture로 검증했습니다. 기본 kit는 shop-only이며 학생 launcher는 `--with-buyer`로 기존 dual-role 의도를 명시합니다. Terra API/model/토큰 상한/개장 gate는 유지하며 market model desk/CLI 전환은 없습니다. 현재 integrity/scope 비교는 새 공식 pin을 사용하고 과거 v5 receipt는 수정하지 않았습니다.
>
> 전체 재현: `.venv/Scripts/python.exe strategy_candidate/verify_all.py`. 오프라인 회귀의 과거 실제 `--live` subprocess는 고정 시각의 unittest로 대체되어 개장 후에도 live를 시작하지 않습니다. 이번 API 요청0·wallet0·등록0·송금0. [마이그레이션 증거](evaluation/kit-v51-migration/README.md) 참조. 아래 날짜별 기록은 역사적 baseline입니다.

> **현재 운영 설정(2026-11-20):** `gpt-6.1-terra` + 학생 소유 production adapter를 launcher의 실제 공식 main/cmd_run/Mind 경로에 연결했습니다. persona/goal은 유지했습니다. [Terra 통합 검증](evaluation/TERRA_INTEGRATION.md): 오프라인35 unittest + 추가4 checks PASS, 새 어댑터를 통한 실제 API1회 PASS. 이는 production 시장 도구 생성이나 등록/정산 완료가 아닙니다.
>
> 아래 20/no-model/PENDING/GPT-4.1-mini 문구는 최초 준비와 baseline의 **역사적 기록**입니다. 별도 [Terra 평가](evaluation/TERRA_EVALUATION.md)의 fixture forge/repair/reuse와 이번 연결 proof를 구별합니다. 현재 check는 `.venv/Scripts/python.exe launch_round4.py`, 전체 무과금 회귀는 `.venv/Scripts/python.exe evaluation/run_terra_regressions.py`입니다. 과거 로그를 덮어쓰는 `verify_offline.py`는 반복 검증에 사용하지 마세요.

> 후속 실제 API 평가 완료: [evaluation/MODEL_EVALUATION.md](evaluation/MODEL_EVALUATION.md).
> 아래 no-model/PENDING은 최초 준비 시점 기록이며 현재 결과가 아닙니다. 실제 모델 24회 호출, baseline 3 PASS / 1 FAIL / 2 NOT_TESTED; 수정판 독립 검증 0/7 PASS. 운영 승인 아님.

## 준비된 것

- `agent.json.goal`에 **실제로 공식 Mind.context가 읽는** bootstrap/전략 지시를 넣었습니다. 별도 bootstrap 파일은 자동 소비되지 않으므로 만들지 않았고 agent 작성으로 보이는 `notes.md`도 만들지 않았습니다. persona/모델/8분·40step 설정은 유지합니다.
- 순서: 카드 GET → 읽기 전용 inventory/status → 영속 memory 시험 → handler/checkout/reconcile. 느린 모델은 전략·모호성, 빠른 **모델 생성** 코드는 거래 검증을 담당하도록 지시했습니다. 이는 정책이며 해당 시장 도구의 구현·가동 완료가 아닙니다.
- `evaluation/run_offline.py`: 변경 없는 공식 `Toolbox.forge/run/load/call` 및 실제 `forge_runner.py` subprocess를 실행합니다. canned source는 **사람 작성 fixture**이며 model-generated 성과가 아닙니다. 빈 role/token/address와 무능력 NoSigner를 쓰므로 Wallet.load/키 생성/서명/pay 서버를 호출하지 않습니다.
- 최초 forge, 실패 fixture 후 수정 fixture, 재로딩/재사용, reload 해시 오염 거절, 파일/network/exec/wallet/identity 거절, 허용 write 왕복, hostile text의 데이터 운반을 검증합니다. guard는 정직한 코드의 권한 검사이지 악성 Python 격리 보안경계가 아닙니다. 해시 검사는 reload 시점 테스트이며 이미 로드된 코드를 매 호출 재검증한다고 주장하지 않습니다.
- `evaluation/reference_memory.py`, `scenarios.json`, `MEMORY_ACCEPTANCE.md`: test-only ingest→persist→새 인스턴스 read, 중복·source 충돌, 잘못된 shop/order/unit/조건, event/observed time, pending/unknown/refused, corrupt fail-closed를 검사합니다. **실제 시장 agent의 메모리는 아직 생성되지 않았습니다.** TTL/견적 최적화/보충 결정 변경은 명세와 실제 구현을 구분했습니다.

## 실행

Git Bash, 학생 round-4 디렉터리에서:

```bash
.venv/Scripts/python.exe evaluation/run_offline.py
```

매번 `evaluation/runs/<UTC>-<unique>/results.json`에 case별 PASS/FAIL/ERROR/PENDING, 실제 테스트 수·시간·source SHA256·모델 설정을 쓰고 `unittest.txt`, JS/공식 source 무변경/scope receipt를 보존합니다. 기존 logs는 덮어쓰지 않습니다. 원래 `verify_offline.py`는 latest 로그를 덮어쓰므로 이번 검증에는 호출하지 않았고 **기존 readiness 7개를 그대로 포함**합니다. 최초 RED 실패도 `evaluation/red-*.txt`로 보존합니다. sandbox 공식 산출물은 evaluation 아래에만 생기고 git 제외됩니다. 제출용 production `tools/`/`logs/forge.jsonl`와 혼합하지 않습니다.

## 검증 결과

실행된 suite: **20 unittest PASS** (기존 readiness 7 + tuning 13), 추가 JS syntax/official integrity/changed-path scope/authored-source secret scan **4 PASS**. 총 case status는 **24 PASS / 6 MODEL PENDING / 0 FAIL / 0 ERROR**입니다. Starlette/httpx의 기존 deprecation warning은 남아 있으며 실패는 아닙니다. 실제 첫 RED 및 첫 green/중간 green receipt는 삭제하지 않았습니다. 후속 `git diff --check`에서 발견한 새 .gitignore EOF 빈 줄은 수정했습니다.

## 벤치마크와 계약 근거

검토한 보고서: `C:/Users/qkrgk/Projects/agent-course-round4-research/round3-pr-benchmark/REPORT.ko.md`. 동료 코드를 복사·실행하지 않았습니다.

- [SungJinho f581a7c](https://github.com/SungJinho/ai-agent-engineering-101/tree/f581a7cf14c1fbdfa31d40832006ce20e96a6ec2): 정확한 지급 join, pending≠failure.
- [yms979 03894d2](https://github.com/yms979/ai-agent-engineering-101/tree/03894d252dbb23f705cc5f6da09f21bbc822cec7): shop×SKU×reason TTL, paid-driven 보충에서 held/inflight 차감.
- [dragonash22 d364cfe](https://github.com/dragonash22/ai-agent-engineering-101/tree/d364cfe83740863c5453aaa7976b0b63539fbd17): 독립 다상점 비교를 R4 동일 조건 all-in 비용으로 변형.

이는 관측 구조의 차용이지 고득점의 인과 원인 증명이 아닙니다. 공식 course pinned `3dd6116ba5ac73ea9a34f31e6afc811389b3cb37` kit5/Week12를 읽었습니다. [ROUND4 pinned 계약](https://github.com/Q00/agent-market/blob/647a45e8312372e2839ecda92c1ff04fc4456a1c/market/ROUND4.md#L18-L47)의 agent간 양측 표준 `1%P+210`과 [고객 credits 경로](https://github.com/Q00/agent-market/blob/647a45e8312372e2839ecda92c1ff04fc4456a1c/market/ROUND4.md#L126-L138)를 구별합니다. 실제 카드의 rounding/gas/재시도 계약은 개장 후 재확인합니다. 성적 목표는 final credits입니다.

## 아직 검증하지 않은 것 / 다음 gate

`results.json`의 MODEL 6개는 **PENDING**입니다. 현재 설정 `gpt-4.1-mini-2025-04-14`를 호출하지 않았고 model forge 신뢰도·자가수정·injection 저항·결제 reasoning·비용/지연·다중 모델 우열은 미검증입니다. echo fixture 통과는 injection 방어 증명이 아닙니다. real model eval은 MEMORY_ACCEPTANCE의 고정 6건을 wallet 없는 별도 평가 환경에서 별도 API 사용 승인 후 실행해야 합니다. 실제 model 출력/usage와 공식 forge 기록을 모두 보존하고 replay를 generation으로 세지 않습니다.

live 거래 gate는 기존 `launch_round4.py --live`만 사용하며 개장·등록·지갑·거래/과금의 별도 권한을 이번 오프라인 통과로 얻지 않습니다. 개장 전 실행 금지. 이번 작업은 no wallet/no model/no market이며 모델 비교가 완료된 것이 아닙니다. 기존 R3 저장소·process·global 환경은 변경하지 않았습니다.

작성/구현: 현재 Hermes acting model(OpenAI Codex 계열). 이번 튜닝에 Claude 호출/검토는 없었습니다. 기존 frontend의 Claude attribution은 SETUP.md와 별개로 보존합니다.

# 고정 판매 QA의 GPT 재생기

이 디렉터리는 실행기만 추가한다. 기존 753건·운영 키트·QA 게이트는 변경하지 않는다. 독립 12턴 인수시험의 **개정 전** 키트는 `187efa0f7c9be0dd29064124bfb8f7a485aa7de61546bb08bd25b2f5e01e38b8`였다. 개정 후에는 최종 독립 승인에서 확인한 **새 SHA**와 해당 `--candidate`를 지정한다. 이전 해시를 최종 승인으로 간주하지 않는다. 구 6/6 게이트는 `round-4/logs/operator_qa_install_01.txt`의 `sales_react_v1/flow` 증거를 재사용한다. 구 견적 후보의 스크립트 모델 결과이며, 이번 후보 또는 GPT 경로의 통과 증거가 아니다.

## 합성 시험 (실제 모델 0회)

저장소 루트에서:

```powershell
.\.venv\Scripts\python.exe -B submissions/25512085/round-4/staging/gpt_corpus_only/selftest.py
```

합성 문의로 재고 조회 → 견적, 가짜 키와 실제 후보 `Signer.grant/do/revoke`를 거친 1회 서명 → 실제 SDK `TaskUpdater` 첨부, 재생의 추가 서명·첨부 0회, 익명 문의, 모델 없는 턴을 확인한다. 실제 판매 로직은 해시 고정 `forge_runner.py --verified` 자식 프로세스에서 실행한다. Signer의 HTTP 전송만 비공개 자식 파이프로 대체한다. 자식 `Kit.sign_jwt`는 패치하지 않는다. 합성 확인 턴은 selftest 전용이고 전체 재생 인터페이스로 생성할 수 없다.

기본 selftest는 당시 빌더로 새 임시 후보를 만들고 측정한 키트 SHA를 출력한다. 이미 만들어 둔 개정 전/후 후보는 `selftest.py --candidate <경로> --candidate-sha256 <그 후보의 manifest.json SHA>`로 어느 것을 검사할지 명시할 수 있다. `SELFTEST.txt`는 개정 전후 새 합성 실행 및 별도 무데이터 SSH 파이프 시험의 증거다.

## 운영자가 인수시험 후 실행할 인터페이스

1. **최종 승인 전에는 아래 외부 모델 명령을 실행하지 않는다.** `staging/conversation_checkout/build.py --out <새 외부 scratch 경로>`로 최종 인수시험과 같은 후보를 빌드한다. 아래 실행기는 빌더를 실행하거나 기존 디렉터리를 덮어쓰지 않는다. 독립 승인 키트 SHA, `manifest.json` SHA-256 및 manifest 안의 세 파일 해시(키트·로직·테스트)를 검증한다.
2. **Aquarium 내부에서만** `C:\ProgramData\AquariumMarketApproval\project\rules\sales_rules.json`의 SHA-256을 취한다. 고정 corpus는 `project\qa\sales_handler`에서 `Corpus.load()`로 원래 manifest와 각 파일을 확인한다. 원문/결과는 복사하지 않는다.
3. **별도 egress 인수 조건:** Aquarium의 승인된 로컬 검토 환경에서 `replay.model_projection(corpus.input_for(case_id))`가 반환하는 현재/동일 task 고객 문의, 가명 및 집계 재고 필드만 검토한다. 검토는 화면/프로세스 메모리 안에서 하고 콘솔·파일 로그·클립보드·SSH로 투영을 내보내지 않는다. 승인된 투영마다 `replay.review_digest(*projection)`의 64자 소문자 SHA-256만, 헤더 없이 줄 단위로 `C:\ProgramData\AquariumMarketApproval\qa-egress\gpt_corpus_only.sha256`에 운영자가 준비한다. 검토하지 않은 투영을 자동 해시해서 승인하지 않는다. 자동 정책에 걸린 원문/식별자/검토 불확실 사례는 별도 모드로 우회할 수 없다. 실행기는 이 파일을 만들거나 변경하지 않는다. SHA-256만 아래 명령에 제공한다.
4. 노트북에서 로그인된 기존 **네이티브 `codex.exe`**와 호스트키가 이미 등록된 `aquarium` SSH 별칭을 사용한다. 실행에는 외부 `gpt-5.6-terra` 사용량이 발생한다(건당 최대 5회, 전체 상한 3,765회이며 타임아웃/CLI 실패 시 중단 가능). 다른 모델로 재시도하지 않는다. 예시 변수는 실행 전에 실제 값으로 채운다.

```powershell
$qa = 'submissions/25512085/round-4/staging/gpt_corpus_only'
$candidateSha = (Get-FileHash -Algorithm SHA256 (Join-Path $candidate 'manifest.json')).Hash.ToLowerInvariant()
$report = Join-Path $qa ("run-" + [guid]::NewGuid().ToString("N") + ".jsonl")
.\.venv\Scripts\python.exe -B "$qa/run.py" --run-pinned-753 `
  --candidate $candidate --candidate-sha256 $candidateSha `
  --approved-kit-sha256 $finalApprovedKitSha `
  --rules-sha256 $aquariumRulesSha --review-sha256 $aquariumEgressReviewSha `
  --codex-exe $nativeCodexExe --report $report
```

원격 주 프로세스와 자식 모두 인터넷 접근 없이 실행한다. 노트북과 Aquarium 간에는 TTY 없는 SSH 파이프만 쓰며, egress를 통과한 모델 입력과 모델 결정을 프로토콜로 교환한다. 원문 corpus, 실제 도구 반환값/예외, 고객에게 전달된 답변, 서명 payload와 첨부, 정답은 노트북에 재전송하거나 보고하지 않는다. 노트북은 빈 작업 디렉터리와 ephemeral Codex를 사용한다. 외부 서비스가 수신한 승인 입력의 보존 정책을 이 실행기로 검증하거나 변경하지는 않는다.

## 판정과 한계

- 한 관측은 고정 `case_id`의 현재 A2A 고객 메시지 한 건이다. 가명을 SDK 메시지에 적용하되 익명은 익명으로 둔다. `args.history`의 고객 문의만 대화 참고 자료로 쓴다. 과거 판매자 응답, 다른 고객 로그, 서명·토큰·PEM·OTP·접근코드, 입력 파일 전문과 `expected`는 모델에 주지 않는다. 과거 응답을 새 checkout lease로 복원하거나, 문의에 없는 수락을 합성하지 않는다.
- 모의 재고는 각 사례의 stock 및 보류 상태에서 판매 가능 SKU·이름·등급·수량을 투영한다. 원래 가격 대역이 있는 사례에서만 기존 `regress.py`처럼 가격을 단위별로 대체하고, 나머지는 후보 로직으로 계산한다. 사례 시계는 판매 판단에 고정하고 지연 시간은 실제 단조 시계로 측정한다. 기존 규칙/atlas/카탈로그 전문 및 과거 대화 로그를 후보 모델에 주지 않으며 구 v90 전용 로딩 경로를 이식하지 않는다. 따라서 기존 v90 도구 직행과 동일한 처리 기회/프롬프트를 재현하는 시험은 아니다.
- 고정 oracle에 실제 SDK 상태 메시지 텍스트, 실제 첨부, 모의 서명, ingress→전달의 경과 시간 및 자동 호출 수를 넘긴다. `oracle_passed`는 원래 독립 판정의 개수일 뿐 최종 통과 개수가 아니다. **`counts.passed`는 외부 CLI의 유효한 ReAct 결정과 원래 oracle 통과가 둘 다 있을 때만 증가**한다. `no_model`, `egress_unreviewed`, `case_blocked`, `model_error`, `gateway_wait`, 미실행은 분모에서 빼지 않는다.
- 종료 코드 `0`은 753/753일 때만, `1`은 집계가 있지만 불통과, `2`는 사전검증/전송/실행 인터페이스 실패다. 이전 정책으로 발급을 기대한 건에 새 확인 방식이 발급하지 않으면 원래 oracle의 실패로 남는다. 모델 없는 결과나 합성 서명 시험으로 이를 대체하지 않는다.
- `--report`는 재생기 폴더 안의 새 JSONL 파일이어야 한다. 각 완료 사례 뒤에 집계 체크포인트를 기록하므로 연결/프로세스 중단 시 마지막으로 판정된 분모와 남은 `not_run`을 보존한다. 정상적인 인터럽트 핸들러에서는 마지막 체크포인트 이후 시작된 모델 요청을 포함한 누적 요청 수도 남긴다. 체크포인트는 최종 통과나 자동 재시작점이 아니다.

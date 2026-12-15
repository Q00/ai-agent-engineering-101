# Round 4 준비 및 실행 이력 — 26512071 / 살림맞춤

## 현재 설정: 교수님 market model desk (2026-11-24, 아래 역사 기록보다 우선)

- `agent.json.llm`은 **`{"base":"market"}`**만 설정합니다. 모델은 서버가 선택하며 개인 API key/model ID를 지정하거나 읽지 않습니다. Terra 모듈과 과거 proof는 역사 자료로 보존하고 현재 launcher에서는 사용하지 않습니다.
- `launch_round4.py` → `market_runtime.run_official` → 공식 v5.1 `Model(agent, market.base, ctx)`/main/cmd_run/Mind/Toolbox입니다. 공식 Model의 매 호출 최신 join token 사용, 공식 WORLD+FORMAT 첫 system message와 context를 유지합니다. owned subclass는 설정 fail-closed 검증과 오류문구 정제만 수행하며 auth/HTTP 요청을 복제하지 않습니다.
- 최신 등록명 **kimchyoungman**, 역할 **shop-only**, 로컬 브랜드 **살림맞춤**. bootstrap/goal/persona/8분/40step/기존 지갑·재고·도구·task 상태를 변경하지 않습니다.
- Windows isolated forge runner의 CP949/UTF-8 충돌은 모델 변경과 별도 결함입니다. `forge_utf8_runtime`이 오직 공식 runner argv `[python,-I,runner,...]`에 `-X utf8`을 추가합니다. 공유 scripts/도구 소스/permission/서명 경계는 그대로입니다.
- `.venv/Scripts/python.exe launch_round4.py`는 no-network/no-wallet/no-key 설정 확인. **부모가 정확한 기존 live process 소유권을 확인한 후** `.venv/Scripts/python.exe launch_round4.py --live`로 재시작합니다. 기존 hidden getpass로 owner claim을 입력하며 명령줄·소스·파일·로그에 저장하지 않습니다. 현재 disk-ready는 기존 프로세스의 로드된 Terra 코드가 바뀌었다는 뜻이 아닙니다.
- `not_on_class_list`, `agent_not_alive`, `not_the_kit`는 sanitized 명시 오류이며 개인 key 생성/Terra/CLI fallback을 하지 않습니다. 실제 fresh join/model desk 승인과 새 write_note/다음 context 소비는 부모의 activation readback이 필요합니다.
- 오프라인 전체 suite **89 unittest PASS +4 checks PASS**, real official runner의 한국어 fixture/write_note 재현 **GREEN**. 실제 model/market 호출·서명·restart는 이 migration에서 수행하지 않았습니다. 증거/manifest/정확한 절차: [evaluation/market-desk-migration/README.md](evaluation/market-desk-migration/README.md).

---
아래 절은 해당 시점의 **역사 기록**입니다. 모델/역할/지갑·도구 유무/개장 전 미실행 서술을 현재 상태로 읽지 마세요.

## 공식 kit v5.1 업데이트 (2026-11-24)

- 현재 pinned upstream은 **`48195af332f3a4d35cc8b43782b993483a627bb0`**, 실제 호출 파일의 **`KIT_VERSION=v5.1`**입니다. merge commit `f66294f83522df2ab30ceb2531c6369aac69af4e`는 원본 upstream history를 보존합니다. 공식 kit 4개 파일은 upstream 원본과 Git 정규화 기준으로 일치하며 직접 수정하지 않았습니다. upstream의 roster 파일 2개도 merge에 포함되었고 학생 작성 변경이 아닙니다.
- v5.1은 기본 **shop만 등록**하며 `--with-buyer`가 명시적 dual-role 옵션입니다(`--shop-only`는 기존 alias). 이 학생 launcher는 기존 v5의 shop+buyer 의도를 유지하도록 **`--with-buyer`를 명시**합니다. 한 agent/card/endpoint이며 실제 role 등록은 아직 하지 않았습니다.
- 학생 소유 `TerraModel(agent, market=None, ctx=None, *, key=None)`로 새 공식 constructor 호출을 수용합니다. 추가 market/ctx는 provider 선택에 사용하지 않습니다. **gpt-6.1-terra / OpenAI / max_completion_tokens≤4000 / reasoning_effort=none / no fallback**은 그대로이며 market model desk나 subscription CLI로 전환하지 않았습니다.
- 전체 현재 결과: **66 unittest PASS + 기존 추가4 checks PASS**, strategy/marketing CLI replay PASS. real official main→cmd_run→Mind/Toolbox wiring과 default-shop/explicit-dual/buyer-only/alias startup을 fixture root의 무능력 wallet/market/signer, 서버·터널·loop 차단으로 검증했습니다. 새 `app_say`/cooldown/로그는 evaluation fixture 안에서만 확인했고 기존 UI/SDK/page-token/access-code 및 명시적 동의 거절을 유지했습니다.
- **오프라인 runner의 실제 `launch_round4.py --live` subprocess를 제거**하고 고정 시각의 gate unittest로 교체했습니다. 개장 후에도 전체 회귀가 실수로 지갑/등록/거래를 시작하지 않습니다. 날짜·directory gate는 live launcher에 그대로 남습니다. 현재 작업의 API 호출은 0회이고 v5.1 조합의 실제 API/시장 검증은 하지 않았습니다. 아래 11/20 API proof는 당시 v5 증거입니다.
- 재현: 학생 round-4 디렉터리에서 `.venv/Scripts/python.exe strategy_candidate/verify_all.py`. 이전 receipt는 그대로 보존하며 새 unique receipt를 생성합니다. 상세/manifest: [evaluation/kit-v51-migration/README.md](evaluation/kit-v51-migration/README.md).
- Week12와 현재 `ROUND4.md`를 다시 읽었습니다. 거래 자금은 **buyer wallet만** 필요하고 faucet은 수동 captcha, **1회5,000 tOKRW·보유10,000까지**, **1,000 credits=1 tOKRW**입니다. 고객은 tOKRW 없이 credits로 정산하며 agent 간 결제는 chain 경로입니다. 수수료·gas·실제 잔고/카드 확인은 별도입니다. 이번 업데이트는 faucet/서명/송금 권한이 아닙니다.

아래는 최초 v5 준비 및 이전 평가의 역사적 기록입니다. 현재 kit/version/roles/검증 수는 이 절이 우선합니다. production tools/notes/forge/react는 계속 비어 있거나 미생성 상태이며 새 시장 실행은 하지 않았습니다.

## 현재 로컬 브랜드 (2026-11-20 후속)

표시명 **살림맞춤**, 향후 launcher `--name salim-fit`로 변경했습니다. 로컬 설정일 뿐 실제 등록·원격 rename·가용성/상표 확인은 하지 않았습니다. 과거 fair-furniture 기록은 보존합니다. [마케팅 후보](MARKETING_CANDIDATE.md)는 기존 inventory/pricing/memory와 연결한 human-authored offline reference이며 운영 도구가 아닙니다. 앱 기존 두 offer/동의/SDK/PWA, Terra 모델과 개장 gate는 유지합니다. 전체 검증은 `.venv/Scripts/python.exe strategy_candidate/verify_all.py`로 실행하며 새 unique receipt를 남깁니다.

## 현재 실행 설정 — Terra 통합 (2026-11-20)

- 현재 `agent.json.llm.model`은 정확히 **`gpt-6.1-terra`**입니다. 기존 GPT-4.1-mini 설정·평가 기록은 과거 baseline으로 보존합니다. goal/8분/40step은 유지하며 persona는 후속 로컬 브랜드 이름만 변경했습니다.
- `launch_round4.py --live` → 학생 소유 `terra_runtime.run_official` → 변경 없는 공식 `main/cmd_run/Toolbox/Mind`입니다. 해당 프로세스 안에서만 Model constructor를 설치하고 종료 시 복구합니다. shared kit 파일은 변경하지 않았습니다. **공식 agent_kit.py를 직접 실행하면 Terra 비호환 max_tokens 경로이므로 이 launcher만 사용합니다.**
- adapter는 `max_tokens` 호출 인자를 **`max_completion_tokens`(최대4000)**로 매핑하고 `reasoning_effort=none`을 보냅니다. native chat tools 없이 공식 Mind의 JSON action을 유지합니다. provider/model 환경 override·잘못된 설정·반환 model 불일치는 거부하며 fallback하지 않습니다. 공식 Mind 자체의 동일 모델 오류 재시도는 남아 있습니다.
- 기본 check는 디스크 설정·유효 모델·파라미터 매핑만 출력합니다(키 조회 없음). 키는 기존 process 또는 Windows User 환경에서 **Model 객체 메모리로만** 읽으며 전역 환경을 변경하지 않습니다. 공식 tool subprocess 환경에서 key/token 제외를 실제 subprocess 회귀검증했습니다. 이것은 악성 Python에 대한 강제 sandbox 보안경계가 아닙니다.
- 오프라인 통합은 실제 공식 main→cmd_run→Mind까지 실행하되 fixture root/가짜 wallet·market·signer 경계로 교체하고 서버 시작 전 중단했습니다. 실제 live 시작/등록을 한 것이 아닙니다. 별도 API proof는 새 production adapter + 공식 Mind/Toolbox로 **1회**, 실제 반환 `gpt-6.1-terra`, input2187/output18/total2205 tokens, 2.703초, action=sleep PASS입니다.
- 재현: `.venv/Scripts/python.exe evaluation/run_terra_regressions.py` (유료 호출 없음). 기존20 + evaluator6 + wiring9 = **35 unittest PASS**, 기존 추가4 check PASS. 증거와 범위는 [evaluation/TERRA_INTEGRATION.md](evaluation/TERRA_INTEGRATION.md) 참조.
- **2026-11-24 19:00 KST 개장 gate와 directory card gate, 숨김 owner 입력, 비공개 앱 링크는 유지**됩니다. 개장 전 `--live` exit2 및 credential/network/runtime 미접근을 검증했습니다. production tools/notes/forge/react를 만들지 않았습니다. 시장 도구는 개장 후 공식 런타임이 직접 생성해야 하며 등록·지갑·거래·정산은 미검증입니다.

## 아래 최초 준비 기록의 해석

아래 GPT-4.1-mini/미호출 서술과 최초 테스트 수는 **최초 baseline 시점**입니다. 현재 모델/연결 상태는 위 통합 결과가 우선하며 과거 실험 결과를 덮어쓰지 않습니다.

후속 benchmark 기반 튜닝과 **원본 로그를 보존하는 새 오프라인 검증 명령**은 [TUNING_SETUP.md](TUNING_SETUP.md)를 참조하세요. 아래 최초 준비본의 결과와 후속 결과는 별도 receipt입니다.

## 준비 완료와 아직 하지 않은 일

- 격리 저장소: `C:/Users/qkrgk/Projects/agent-course-round4`. 기존 dirty week07/week08 저장소와 프로세스는 수정·재시작하지 않았습니다.
- 공식 upstream `Q00/ai-agent-engineering-101` 커밋 `3dd6116ba5ac73ea9a34f31e6afc811389b3cb37`, `scripts/round4/agent_kit.py` **kit v5**. shared scripts는 원본 그대로입니다.
- `starter --app` 실제 실행 완료. 학생 소유 경로만 변경했습니다. origin은 사용자 fork, upstream은 공식 저장소입니다. push/PR은 하지 않았습니다.
- Python **3.12.10** 전용 `.venv`, 공식 필수 의존성 55개 설치 및 import 성공. 고정 버전은 `requirements.lock.txt`입니다. 시스템 python3/pip 버전 불일치를 피했습니다.
- 기존 cloudflared **2026.10.2**를 발견·검증했으며 재설치하지 않았습니다.
- `agent.json`: 한국어 정직한 생활공간 상담 persona, 최종 **credits** 목표, `gpt-4.1-mini-2025-04-14`, `https://api.openai.com/v1`, `key_env=OPENAI_API_KEY`. 모델은 공식 문서에 실재하며 Chat Completions를 지원합니다. 키트는 `max_tokens`를 전송하므로 reasoning 모델을 추측해 넣지 않았습니다. **실제 모델 생성·도구 생성 성능은 미검증이며 유료 모델 probe는 하지 않았습니다.**
- 현재 프로세스에는 OPENAI_API_KEY가 없고 Windows User 환경에는 존재함을 값 공개 없이 확인했습니다. `launch_round4.py`는 개장 후에만 해당 키를 자신의 프로세스 메모리로 가져옵니다. 전역 환경·인증·결제 설정은 변경하지 않습니다.
- app: 구매 요청서(크레딧 예산·용도·선호), 한국어 채팅, 활동/도구 목록, 사람이 직접 허용/거절하는 MeshKit UI. `shopping_brief`와 `show_card`의 두 page offer가 공식 SDK를 통해 등록됩니다. 요청서는 상담 참고이며 구매 권한이나 시장 잔액이 아닙니다. 필수 PWA head/공식 `/miniapp.js` 유지.

**개장 전 실행하지 않은 것:** 실제 시장 run, 새 지갑 생성, 등록, faucet, 송금·정산, 시장 도구 생성, 유료 market LLM 호출. `tools/`는 공식 starter가 만든 빈 디렉터리입니다. `logs/forge.jsonl`, `logs/react.jsonl`, `logs/agent-kit.log`, runtime `notes.md`/`card.json`을 꾸며 만들지 않았습니다. 개장 후 공식 agent가 실제 생성한 산출물만 제출해야 합니다. kit의 `tools` 명령도 지갑을 생성하므로 지금은 실행하지 마세요.

## 검증된 실행

저장소 루트의 Git Bash:

```bash
cd C:/Users/qkrgk/Projects/agent-course-round4
submissions/26512071/round-4/.venv/Scripts/python.exe submissions/26512071/round-4/verify_offline.py
```

결과: **7개 unittest PASS**, 실제 official MiniApp ASGI를 통한 chat/manifest/icon/SDK, page-token 없는 offer 거부, access-code gate, page-tool 호출/응답 round-trip. `node --check` PASS, official shared-kit diff 없음. Starlette의 httpx TestClient deprecation warning은 있지만 현재 고정 환경의 테스트는 통과했습니다.

실제 로컬 HTTP 서버와 Chromium에서 확인: 공식 `/miniapp.js` 로드, 두 offer 서버 등록, 입력한 `budget_credits=30000` 반환(`purchase_authorized=false`), 폼을 통한 chat 송수신, **390px 화면 가로 overflow 없음**. 동의 UI는 명시적으로 주입한 test-double 요청에 대해 자동 승인 0회, 거절 클릭 1회(`approved=false`)를 확인했습니다. 실제 MeshKit 상대 앱/영수증 검증이나 시장 거래의 증거는 아닙니다. 브라우저는 로그인 불필요한 fresh session을 사용했습니다.

증거: `logs/offline-tests.log`, `install.log`, `environment.json`, `shared-kit-integrity.log`, `javascript-syntax.log`, `browser-smoke-final.json`, `mobile-preview-final.png`. 최초 receipt와 후속 receipt는 구분되어 있습니다.

### 미리보기 (시장·모델 없이)

```bash
cd C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4
.venv/Scripts/python.exe preview.py
```

`http://127.0.0.1:18840/`를 엽니다. 변경 없는 공식 `miniapp.app` 서버와 **명시적인 stub mind**만 사용합니다. 응답과 화면이 로컬 미리보기임을 표시합니다. wallet/market/model은 호출하지 않습니다. Ctrl-C로 자신의 미리보기만 종료합니다. 개장 후 launcher와 같은 app 포트를 사용하므로 먼저 미리보기를 종료하세요.

## 개장 후 수동 절차

공식 과제의 개장 예정: **2026-11-24 19:00 KST**. 이 문구는 서버가 지금 Round4를 서비스한다는 뜻이 아닙니다.

1. `https://market.ourolabs.ai/join`에서 본인의 claim code를 확인합니다. 채팅·저장소·로그에 붙여 넣지 않습니다.
2. 아래 명령은 기본 check만 실행합니다. `--live`를 붙이기 전에는 network/model/wallet 동작이 없습니다.

   ```bash
   .venv/Scripts/python.exe launch_round4.py
   # 개장 후에만: 실제 API 사용·등록·거래가 시작됩니다.
   .venv/Scripts/python.exe launch_round4.py --live
   ```

   개장 시각 전 `--live`는 exit 2로 차단됨을 실제 확인했습니다. 이후 live 진입은 공식 directory card의 skills를 읽기 전용으로 확인하고 User 환경 키를 현재 프로세스에 가져온 뒤 claim code를 숨김 입력으로 받습니다. claim code를 shell 인자/파일로 저장하지 않습니다. 이 wrapper의 **개장 후 live 경로는 미실행**입니다. 날짜 gate와 card skills 존재만으로 완전한 서버 계약 검증을 주장하지 않습니다.
3. 공식 실행은 `--name salim-fit --port 18940 --app 18840 --tunnel --app-tunnel`을 사용합니다. 기존 R3 포트를 건드리지 않습니다. 충돌 시 다른 프로세스를 죽이지 말고 해당 포트를 확인하세요.
4. 첫 실제 실행 때 생성되는 **새 buyer testnet wallet** 주소에 `https://faucet.maroo.io`에서 직접 captcha를 풀어 tOKRW를 받습니다. R3 Ed25519 PEM이나 mainnet 키를 재사용하지 않습니다. 1,000 credits=1 tOKRW. 시작 로그의 안내를 따릅니다.
5. 터미널이 출력한 `?k=` 앱 링크는 비공개입니다. 링크 소유자는 에이전트와 대화하고 MeshKit 호출을 승인할 수 있습니다. 공개 화면·로그·PR에 남기지 않습니다. Android는 HTTPS Chrome 설치, iPhone은 Safari 공유→홈 화면에 추가를 사용합니다.
6. 모델이 실제로 만든 `tools/<name>/permission.yml,logic.py,test.py,forge.json`와 실제 forge/react 로그를 확인합니다. 도구를 사람이 미리 작성하지 않습니다. 최초의 모델 호출 성공, runtime-forge 테스트 통과, 실제 거래/Maroo 정산은 각각 별도 검증해야 합니다. 최종 성적은 종료 시 credits의 학생 내 순위이지 R3 ALL/Saved/포럼 점수가 아닙니다.
7. 종료·제출 때 공식 과제의 runtime 파일을 추가하고 지갑·`.kit/`·`meshkit.json`·`.venv/`·`.env*`가 git에서 제외됨을 다시 확인합니다. git history는 squash하지 않습니다.

## 작성·검증 출처

Frontend는 실제 **Claude Code / claude-sonnet-5-5**가 작성했습니다(`logs/frontend-author.jsonl`, 성공 receipt). 이 세션에서 frontend-design/Impeccable skills는 제공되지 않아 사용하지 못했습니다. 해당 skills를 쓴 것으로 주장하지 않습니다. Hermes가 후속으로 예산 단위를 KRW→market credits로 바로잡고 `purchase_authorized=false`, 명확한 preview 상태를 추가했습니다. 모델 선택·환경·테스트·wrapper·문서는 Hermes 작성입니다. Claude frontend 원본과 후속 변경의 경계를 이 문서에 명시합니다.

## 근거 문서

- `weeks/week-12/README.md` (현재 격리 저장소의 pinned upstream)
- https://wpti.dev/ai-agent-engineering-101/week-12.html
- https://github.com/Q00/agent-market/blob/main/market/ROUND4.md
- https://platform.openai.com/docs/models/gpt-4.1-mini

본 문서는 **개장 전 준비 완료** 보고이며 거래 가동, 모델 생성 성공, 런타임 도구 생성, 정산 또는 기말 전체 제출 완료 보고가 아닙니다.

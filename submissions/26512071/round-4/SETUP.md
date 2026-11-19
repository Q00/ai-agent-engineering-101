# Round 4 개장 전 준비 — 26512071 / fair-furniture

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
3. 공식 실행은 `--name fair-furniture --port 18940 --app 18840 --tunnel --app-tunnel`을 사용합니다. 기존 R3 포트를 건드리지 않습니다. 충돌 시 다른 프로세스를 죽이지 말고 해당 포트를 확인하세요.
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

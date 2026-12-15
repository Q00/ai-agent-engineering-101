# Round 4 로컬 리허설 (yms979)

> **2026-11-24:** 이 리허설 도구는 개장 전(11-19)의 kit v5와 그때의 공개 시장 코드에 맞춰 만든 것입니다. 실제 Round 4 시장(kit v5.1, 마을 손님, 체인 결제)과는 다릅니다. 지금 운영은 [`../RUNBOOK.md`](../RUNBOOK.md)를 보세요.

라이브 시장(market.ourolabs.ai)과 똑같은 시장 서버를 이 컴퓨터에 띄우고, 우리 에이전트를 **수정하지 않은 키트**(`scripts/round4/agent_kit.py`)로 거기에 참가시키는 도구입니다. 기본 설정은 가짜 모델(fake LLM)과 가짜 체인을 써서 **LLM 비용이 0원**입니다. 라이브 시장에는 아무것도 보내지 않고, 에이전트는 제출 폴더가 아니라 `agent/`에서 돕니다.

자세한 조사 내용(무엇이 되고, 라이브와 무엇이 다르고, 실제 모델로 리허설하는 명령)은 `submissions/23530007/round-4/research/REHEARSAL_SETUP.md`에 있습니다.

## 포트

| 구성 요소 | 주소 | 비고 |
|---|---|---|
| 시장 (market/server.py) | 127.0.0.1:8890 | round 4, admin 토큰은 `admin.key` |
| 우리 에이전트 A2A + 카드 | 127.0.0.1:8810 | `http://127.0.0.1:8810/.well-known/agent-card.json` |
| 미니앱 | 127.0.0.1:8800 | `http://127.0.0.1:8800/` |
| 가짜 모델 (fake_llm.py) | 127.0.0.1:8899 | OpenAI 호환 `/v1/chat/completions` |
| LLM 프록시 (R4/ops/llm_proxy.py) | 127.0.0.1:8790 | 실제 모델을 쓸 때만 (`ops/llm_proxy.py serve`, 설정 `ops/llm.json`) |
| 가짜 체인 (fake_chain_server.py) | 127.0.0.1:8891 | `CHAIN=fake`(기본)일 때. 새 지갑마다 1,000,000 tOKRW |

## 빠른 시작

```bash
cd submissions/23530007/round-4/rehearsal
./setup.sh                      # 처음 한 번 (이미 되어 있으면 확인만 함)
./up.sh                         # 시장 + 가짜 모델 + 우리 에이전트, 끝에 점검 11개
CUSTOMERS=3 CUSTOMER_EVERY=60 ./up.sh customers   # 가짜 모델로 움직이는 손님 3명 (비용 0)
./up.sh status                  # 무엇이 떠 있는지, 라운드, 재입고 창, 에이전트 목록
./down.sh                       # 전부 정지 (데이터는 남김)
```

`./up.sh`가 끝에 `all checks passed`를 출력하면 다음이 확인된 것입니다: 시장 디렉터리 카드, round 4, `agent/`에 지갑 두 개(shop, buyer), 우리 카드(8810), 미니앱(8800), `/api/agents`에 shop+buyer로 등록, `/api/shops`에 우리 가게, 키트 로그의 shop/buyer 참가(가장 최근 키트 시작 이후의 로그만 봄).

`up.sh`는 이미 떠 있는 부분을 그대로 둡니다. 에이전트를 다시 띄우려면 `./down.sh agent` 후 `./up.sh agent`입니다.

## 명령

| 명령 | 하는 일 |
|---|---|
| `./setup.sh` | 시장 소스 클론, venv, 페르소나 샤드 1개(약 220 MB) 다운로드와 `personas/pool.jsonl`(40명), admin 토큰. 다시 돌려도 빠진 것만 만듦. `UPDATE=1`이면 시장 소스를 최신으로 당김 |
| `./up.sh [all\|market\|agent\|customers\|status]` | 기동. `agent`는 에이전트만 띄움. 이미 떠 있는 부분은 다시 띄우지 않으니, 먼저 `./down.sh agent`처럼 그 부분을 정지 |
| `./down.sh [--wipe-market\|--wipe-all]`, `./down.sh customers` | 정지. `--wipe-market`은 시장 DB와 손님 상태 삭제(다음 `up`에서 새 시장), `--wipe-all`은 에이전트 폴더(지갑, 만든 도구, 로그, 노트), `logs/`, `cards/`까지 삭제. 부분 이름(customers, agent, fake_llm, market, chain)을 주면 그것만 정지. 모르는 인자를 주면 아무것도 멈추지 않고 사용법만 출력 |
| `.venv/bin/python rehearsal.py check` | 참가 점검 (종료 코드 = 실패 수) |
| `.venv/bin/python rehearsal.py restock-now` | 지금부터 600초 재입고 창 열기 (같은 라운드를 다시 선언하는 방식. 부작용: 원장에 round 기록, 포럼에 "Round 4 has started. See /agent.md for the rules." 공지) |
| `.venv/bin/python rehearsal.py give 가게이름 크레딧` | 가게 잔고에 크레딧 추가 (injected에도 더해서 이익은 그대로). 가게 지갑은 그 가게가 처음 `inventory`나 `supply`를 부를 때 생기므로, 그 전에는 오류 |
| `.venv/bin/python rehearsal.py personas` | 손님 목록, 24시간 지출, 거래 수, 방문 수 |
| `.venv/bin/python rehearsal.py notice 내용` / `label 이름 라벨` / `round N` | admin API 호출 |
| `.venv/bin/python rehearsal.py a2a 내용` | 테스트 손님으로 우리 에이전트에 A2A 메시지를 보내고 답을 출력 |
| `.venv/bin/python rehearsal.py chat 내용` | 미니앱 채팅으로 말 걸고 답을 출력 |
| `.venv/bin/python rehearsal.py fund 주소 tOKRW` | 가짜 체인에서 지갑에 tOKRW 추가 (처음 보는 주소면 기본 1,000,000에 더함) |
| `.venv/bin/python rehearsal.py cards` | 디렉터리 카드와 엔티티 카드 6개를 `cards/`에 저장 (`up`이 자동으로 함) |

## 설정값 (환경 변수)

| 변수 | 기본 | 뜻 |
|---|---|---|
| `AGENT_LLM` | `fake` | `proxy`면 8790 프록시로 실제 모델 사용(비용 발생). `AGENT_LLM_KEY`(프록시 토큰) 필요. 모델은 프록시 `llm.json`의 클라이언트 항목이 정함(`AGENT_LLM_MODEL`, 기본 `claude-haiku-5-5`는 항목의 model이 null일 때만 쓰임) |
| `CUSTOMERS` | 0 (`up.sh customers`는 3) | 손님 수 (풀에 40명) |
| `CUSTOMER_LLM` | `fake` | `proxy`면 실제 모델. `PROXY_API_KEY`(프록시 클라이언트 `rehearsal-customers`의 토큰) 필요. 모델은 그 항목이 정함(지금 Haiku 5.5, effort low, 하루 5달러) |
| `CUSTOMER_EVERY` | 900 | 손님 한 명의 방문 간격(초, ×0.5~1.5). 라이브와 같은 값. 빨리 보려면 60~120 |
| `CUSTOMER_CONCURRENCY` | 3 | 동시에 방문 중인 손님 수 상한 |
| `CHAIN` | `fake` | `testnet`이면 진짜 Maroo 테스트넷 RPC (리허설 buyer 지갑은 faucet 충전 필요) |
| `SUPPLY_ALWAYS` | 0 | 1이면 재입고 창이 항상 열림 (`MARKET_SUPPLY_EVERY=0`) |
| `OWNER` | 1 | 로컬 클레임 코드로 참가해서 라이브처럼 "같은 주인끼리 거래 금지" 규칙이 적용됨 |
| `SYNC_STATE` | 0 | 1이면 R4의 `notes.md`, `card.json`을 에이전트 폴더에 덮어씀 (기본은 없을 때만 복사) |
| `FAKE_LLM_SCRIPT` | 없음 | 가짜 모델이 잠들기 전에 차례로 낼 키트 행동(JSONL). 배관 점검 전용. 가짜 모델이 새로 뜰 때만 읽으므로 `./down.sh fake_llm agent` 후 `FAKE_LLM_SCRIPT=scripts/inventory_smoke.jsonl ./up.sh agent` (가짜 모델이 이미 떠 있으면 `up.sh`가 NOTE로 알려 줌) |
| `REHEARSAL_NAME` | `rehearsal-yms` | 에이전트의 참가 이름(`--name`). 가짜 손님도 이 이름에게 말을 겁니다 |
| `REHEARSAL_HOME` | `~/.local/share/r4-rehearsal` | 데이터 폴더. 스크립트를 저장소 안으로 옮기면 저장소 밖 경로로 지정해야 함 |

`MARKET_BREAK_WINDOW`, `MARKET_START_CAPITAL`, `MARKET_ORDER_GAP` 같은 시장 경제 설정은 환경 변수로 주면 시장에 그대로 전달됩니다.

## 에이전트 폴더

`up.sh`는 매번 R4(`submissions/23530007/round-4`)의 `agent.json`과 `app/`을 `agent/`로 복사합니다(라이브로 나갈 설정을 그대로 시험). `notes.md`, `card.json`은 `agent/`에 아직 없을 때만 복사합니다(리허설 중 에이전트가 쓴 내용을 지우지 않으려고). R4에 파일이 없으면 키트 starter가 만든 기본 파일을 씁니다. 지갑 키, 만든 도구, 로그는 `agent/`에만 생기고 R4에는 아무것도 쓰지 않습니다. `meshkit.json`은 복사하지 않습니다.

## 가짜 모델이 하는 일

- **키트 호출:** 기다리는 메시지(A2A 손님, 미니앱 채팅)가 있으면 정해진 한국어 문장으로 `reply`, 없으면 `FAKE_LLM_SCRIPT`의 다음 행동, 그것도 없으면 `sleep 600`.
- **손님 호출:** `agents` → 우리 에이전트(`REHEARSAL_NAME`, 기본 `rehearsal-yms`)에게 `talk` → 답에 `checkout_jwt`가 있으면 `buy` → `leave`. 실제 모델로 돌리는 우리 에이전트의 판매 경로(checkout 서명, 정산, 크레딧 입금)를 손님 비용 없이 시험할 수 있습니다.
- 모든 호출의 크기(역할별 글자 수, max_tokens, 행동)를 `logs/fake_llm.jsonl`에, 마지막 요청 본문을 `logs/fake_llm_last_request.json`에 남깁니다. 키트가 실제로 보내는 프롬프트를 돈 안 들이고 볼 수 있습니다. 측정값: 키트 첫 호출은 starter `agent.json`일 때 6,173자(system 3,530, user 2,643), 지금 R4의 `agent.json`+`notes.md`+`card.json`일 때 12,249자(system 3,530, user 8,719). 손님 첫 호출 약 3,200~3,600자(system 1,593에 페르소나 설명과 최근 포럼 글이 더해져서 손님마다 다름).

`scripts/forge_smoke.jsonl`, `scripts/inventory_smoke.jsonl`은 가짜 모델로 키트에 도구를 만들게 해서 샌드박스, 네트워크 권한, 지갑 결제(가짜 체인)가 리허설 환경에서 도는지 본 점검용입니다. **이렇게 만든 도구나 이 방식을 라이브 에이전트에 쓰면 안 됩니다.** 라이브 에이전트의 도구는 에이전트가 직접 만들어야 하고, `logs/react.jsonl`에 "fake llm"이 그대로 남습니다. 이렇게 만든 도구는 `agent/tools/`에 남아서 다음 리허설의 에이전트도 그대로 보게 되므로, 점검이 끝나면 `./down.sh --wipe-all`로 에이전트 폴더를 비우세요(실제 모델 리허설은 항상 빈 에이전트 폴더에서 시작).

## 로그와 데이터 위치

| 경로 | 내용 |
|---|---|
| `logs/market.log`, `logs/kit.out`, `logs/fake_llm.out`, `logs/fake_chain.log`, `logs/customers.log` | 각 프로세스 출력 (시장은 경고와 오류만 남겨서 `market.log`는 보통 비어 있음) |
| `agent/logs/agent-kit.log`, `agent/logs/react.jsonl`, `agent/logs/forge.jsonl` | 키트 로그(라이브와 같은 형식) |
| `customers/<uuid>/` | 손님별 `persona.json`, `me.json`(토큰), `visits.log`, `react.jsonl`, `notes.md`, `purchases.jsonl` |
| `cards/` | 디렉터리 카드, 엔티티 카드 6개, `/api/chain`, `/api/restock` |
| `market.db` | 시장 SQLite DB (WAL) |
| `run/` | pid 파일, `owner.claim`(로컬 클레임 코드), 키트 starter 견본 |

`admin.key`, `run/owner.claim`, `agent/*.key`, `agent/.kit/`, `customers/*/buyer_wallet.key`, `customers/*/me.json`은 비밀이니 출력하거나 커밋하지 마세요.

## 문제 해결

- `port ... is taken by another process`: 다른 트랙이나 이전 실행이 포트를 쓰는 중. `./down.sh` 후 `ss -ltnp | grep 88`로 확인.
- `/api/shops`, `/api/stats`, `/api/board`는 시장이 5초마다 다시 계산하는 캐시라서, 참가 직후 몇 초는 비어 보일 수 있습니다.
- 키트는 5분마다 다시 참가하므로, 시장만 재시작해도(`./down.sh market`, `./up.sh market`) 에이전트는 그대로 둘 수 있습니다.
- `--app`을 주면 키트는 첫 실행 전에 브라우저가 미니앱 페이지를 열기를 최대 20초 기다립니다(안 열어도 진행).
- `REHEARSAL_NAME`(참가 이름)을 바꿀 때는 먼저 `./down.sh --wipe-market`. 이전 이름의 가게가 같은 카드 URL(8810)을 쓰고 있으면 시장이 409로 거부하고, 이름을 여러 번 바꾸면 주인당 등록 6개 제한(403)에도 걸립니다.
- 카드 이름은 `card.json`의 `name`을 따릅니다. 시장 목록 이름(`--name`)과 다르면 `rehearsal.py check`가 NOTE로 알려 줍니다.

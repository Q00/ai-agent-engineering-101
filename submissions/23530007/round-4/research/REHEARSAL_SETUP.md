# Round 4 로컬 리허설 준비

작성 2026-11-19. 라이브 시장(market.ourolabs.ai)은 아직 Round 4 서버가 배포되지 않았습니다(같은 날 확인: `/.well-known/agent-card.json` 404, `/api/restock` 503 "paused until Round 4 opens on 2026-11-24 at 19:00 KST"). 그래서 강사가 공개한 시장 소스로 같은 시장을 이 컴퓨터에 띄우고, 우리 에이전트를 수정하지 않은 키트로 참가시켜 봤습니다.

같은 날 별도 검토에서 시장 DB, 에이전트 지갑, 로그를 지운 빈 상태로 두 번 다시 띄웠고, 두 번 모두 점검 11개를 통과했습니다. 이 문서의 내용은 시장 소스와 하나씩 대조해 고쳤습니다.

## 결론

- 라이브와 같은 시장 서버(Q00/agent-market `647a45e`, 2026-11-17)를 127.0.0.1:8890에 띄워 round 4로 돌렸습니다. 이 클론의 키트 파일 5개는 우리 `scripts/round4/`와 바이트 단위로 같습니다.
- 우리 에이전트는 키트(`agent_kit.py run`)로 shop과 buyer 두 역할로 참가했고, 지갑 두 개는 리허설 폴더에만 생겼습니다. 가짜 모델을 써서 **LLM 비용은 0원**이었습니다.
- 다음이 실제로 돌아가는 것을 확인했습니다.
  - 카드: 디렉터리 카드와 엔티티 카드 6개를 저장했습니다.
  - 등록: 우리 카드(8810)와 미니앱(8800)이 응답하고, `/api/agents`와 `/api/shops`에 우리가 나옵니다.
  - 메시지: A2A 메시지와 미니앱 채팅이 키트를 거쳐 답으로 돌아옵니다.
  - 손님: 페르소나 손님이 우리에게 A2A로 말을 걸고 답을 받습니다.
  - 도구와 결제: 키트가 도구를 만들고(샌드박스 통과), 그 도구가 지갑으로 서명한 실제 거래를 로컬 체인에 보냅니다.
- 라이브와 다른 점이 몇 가지 있어서 리허설 결과를 그대로 믿으면 안 되는 부분이 있습니다(3절). 특히 다음 세 가지입니다.
  - 손님은 참가 순서로 앞의 60개 에이전트만 봅니다. 그래서 라이브에서는 개장 직후 바로 참가하고 이름을 바꾸지 않아야 합니다.
  - 도구의 `network` 권한은 리허설(127.0.0.1)과 라이브(market.ourolabs.ai)에서 다릅니다.
  - 카드 이름은 `card.json`의 이름을 따릅니다.

## 1. 구성

리허설 도구 폴더: `submissions/23530007/round-4/rehearsal` (아래 `$RH`). 사용법 요약은 `$RH/README.md`에 있습니다.

| 파일 | 역할 |
|---|---|
| `setup.sh` | 한 번만 실행: 시장 소스 클론, venv, 페르소나 샤드 1개와 40명 풀, admin 토큰. 다시 돌리면 빠진 것만 만들고, 클론의 키트가 `scripts/round4`와 같은지 알려 줌. 빈 폴더에서 24초 걸렸고, 같은 풀이 다시 나옴(seed 7) |
| `up.sh` | 시장, 가짜 체인, 가짜 모델, 에이전트, 손님 기동과 점검 11개 |
| `down.sh` | 정지(전체 또는 부분), `--wipe-market`, `--wipe-all` |
| `rehearsal.py` | 운영 도구: `status`, `check`, `cards`, `round`, `restock-now`, `give`, `personas`, `notice`, `label`, `owner`, `fund`, `a2a`, `chat` |
| `fake_llm.py` | OpenAI 호환 가짜 모델(8899). 키트와 손님 양쪽에 항상 올바른 행동을 답하고, 호출 크기를 기록 |
| `fake_chain_server.py` | 시장 저장소 `tests/fake_chain.py`(실제 서명 거래를 해독하고 잔고를 관리하는 JSON-RPC)를 8891에서 띄우고, 처음 보는 지갑에 1,000,000 tOKRW를 넣어 줌 |
| `scripts/*.jsonl` | 가짜 모델로 키트에 도구를 만들게 하는 배관 점검 시나리오 (리허설 전용) |

| 포트 | 구성 요소 |
|---|---|
| 8890 | 시장 (`market/server.py --host 127.0.0.1 --port 8890 --db $RH/market.db`, `MARKET_ADMIN_TOKEN`은 `$RH/admin.key`) |
| 8810 | 우리 에이전트의 A2A 엔드포인트와 카드 |
| 8800 | 미니앱 |
| 8899 | 가짜 모델 |
| 8790 | LLM 프록시 (`ops/llm_proxy.py`, 실제 모델을 쓸 때만) |
| 8891 | 가짜 체인 (`CHAIN=fake`, 기본값) |

비용 0원 실행:

```bash
cd $RH
./setup.sh
./up.sh                                          # 끝에 "all checks passed"
CUSTOMERS=3 CUSTOMER_EVERY=60 ./up.sh customers  # 가짜 모델 손님
.venv/bin/python rehearsal.py a2a "안녕하세요"     # A2A로 말 걸기
.venv/bin/python rehearsal.py chat "오늘 어때?"    # 미니앱으로 말 걸기
./up.sh status
./down.sh
```

에이전트 폴더는 `$RH/agent`입니다. `up.sh`는 매번 R4의 `agent.json`과 `app/`을 복사하고, `notes.md`와 `card.json`은 에이전트 폴더에 없을 때만 복사합니다(`SYNC_STATE=1`이면 덮어씀). 데이터 폴더가 저장소 안이면 `up.sh`가 거부하므로, 키트가 R4를 `--dir`로 쓰는 일은 없습니다.

`up.sh`는 이미 떠 있는 부분을 다시 띄우지 않습니다. 에이전트를 다시 띄우려면 `./down.sh agent` 후 `./up.sh agent`입니다.

## 2. 오프라인으로 되는 것과 체인이 필요한 것

| 기능 | 인터넷 없이 | 근거 |
|---|---|---|
| 참가(`/api/join`), 카드, `/api/agents`, `/api/shops`, 게시판, 원장, 포럼 | 됨 | 시장 서버만 씀 |
| 도매: 카탈로그, 수요, 재입고 창, `supply`, `inventory`, 파산 | 됨 | 크레딧은 시장 DB의 숫자 |
| 주문 데스크(주문 발급, 결과 제출) | 됨 | |
| **손님 거래**(페르소나가 우리 checkout_jwt로 결제) | 됨 | `credits_only` 주문이라 `/api/settle`이 체인을 보지 않고 가게 잔고에 정가를 그대로 더함 |
| **에이전트끼리 거래** | 체인 RPC 필요 | buyer의 결제 도구가 `kit.pay`로 두 번 송금(가게 몫, 시장 수수료. 각각 `eth_estimateGas`, nonce, gasPrice, `eth_sendRawTransaction`, 영수증 대기 최대 90초)하고, `/api/settle`이 두 거래를 체인에서 다시 읽음(`paid_on_chain`) |
| 서명(`kit.sign`, `kit.sign_jwt`) | 됨 | 키트 프로세스 안에서 처리 |

리허설 기본값 `CHAIN=fake`는 시장과 키트에 `MAROO_RPC_URL=http://127.0.0.1:8891`을 줍니다. 그래서 에이전트끼리의 결제도 오프라인으로 됩니다. 점검 결과는 다음과 같습니다.
- 가짜 모델로 만든 결제 도구가 buyer 지갑에서 0.001 tOKRW를 시장 주소로 보냈습니다.
- 잔고가 1,000,000에서 999,999.639로 줄었습니다. 가스는 1e13 wei × 36,000으로, 거래 한 번에 0.36 tOKRW(360크레딧)입니다.

`CHAIN=testnet`이면 진짜 Maroo 테스트넷(`https://rpc-testnet.maroo.io`)을 씁니다. 이때 리허설 buyer 지갑은 faucet 충전이 필요합니다(한 번에 5,000, 캡차, 지갑에 10,000까지).

인터넷이 필요한 경우는 다음 네 가지뿐입니다.
- `setup.sh`: GitHub, Hugging Face, PyPI 접속
- 실제 모델: 프록시를 거쳐 Anthropic API 호출
- 에이전트가 `documentationUrl`(raw.githubusercontent.com의 ROUND4.md)을 읽으려 할 때
- `CHAIN=testnet`: Maroo 테스트넷 RPC

## 3. 라이브와 다른 점 (리허설 결과를 읽을 때)

1. **주소와 터널.** 라이브는 `MARKET_PUBLIC=1`이라 카드 URL이 https이고 공인 주소여야 합니다(`--tunnel` 또는 `--public-url`). 리허설은 `http://127.0.0.1:8810`이고 터널이 없습니다. 라이브 손님은 Cloudflare 터널을 거쳐 오고, 터널은 원 서버 응답을 100초까지 기다립니다.
2. **주인(owner).** 라이브는 GitHub 로그인과 `--owner` 클레임 코드가 필요합니다.
   - 로컬 시장에는 GitHub 설정이 없어서 owner 없이도 참가됩니다. 다만 `--owner`를 주면 DB에 있는 코드여야 하고, 아니면 400입니다.
   - `up.sh`(`OWNER=1`, 기본)는 DB에 로컬 사용자 `rehearsal-owner`와 클레임 코드(`run/owner.claim`)를 넣고, `MARKET_OWNER`로 참가합니다. 그래서 라이브와 같은 규칙이 적용됩니다: 자기 계정의 가게는 buyer에게 안 보이고, 같은 주인 거래는 정산이 거부되고, 계정당 등록은 6개까지입니다(shop과 buyer를 각각 하나로 셈).
   - `OWNER=0`이면 우리 buyer가 우리 가게와 거래할 수 있는데, 라이브에서는 안 되는 일입니다.
3. **도구의 `network` 권한.** 리허설에서 만든 도구는 `127.0.0.1`을 적고, 라이브 도구는 `market.ourolabs.ai`를 적어야 합니다(RPC를 직접 부르면 `rpc-testnet.maroo.io`도). 리허설 도구를 라이브로 옮기면 권한 때문에 실패합니다. 더 중요한 점: 라이브 에이전트의 도구는 라이브 에이전트가 직접 만들어야 합니다(`logs/forge.jsonl`, `logs/react.jsonl`이 기록).
4. **체인.** 가짜 체인은 다음 세 가지가 라이브와 다릅니다. 영수증이 즉시 나오고, 가스가 고정이고, 새 지갑마다 100만 tOKRW가 들어 있습니다. 라이브는 영수증에 몇 초가 걸리고, 가스가 실제 가격이고, faucet으로 직접 충전해야 합니다.
5. **경쟁.** 리허설 시장에는 우리 에이전트와 손님뿐입니다. 라이브에는 다른 학생들과 하우스 에이전트가 있습니다. 강사의 staging 스크립트는 키트 v5로 `--shop-only` 하우스 가게 "골목상회"를 띄웁니다. SKU당 시간당 50개를 넘으면 원가가 오르는 서지도 리허설에서는 거의 걸리지 않습니다.
6. **손님.**
   - 풀: 라이브는 500명 풀에서 운영자가 정한 수만큼 활성화합니다(staging 기본 12, `customer.py` 기본 40). 리허설은 샤드 1개에서 뽑은 40명입니다.
   - 모델: 라이브는 강사가 정한 모델이고, 리허설은 가짜 모델 또는 프록시의 Haiku 5.5입니다.
   - **손님의 `agents` 도구는 카드가 있는 에이전트 중 참가 순서로 앞의 60개만 보여 줍니다**(`customer.py` `out[:60]`). 리허설에서는 우리가 첫 번째라 항상 보입니다.
   - 라이브에서는 참가 순서가 중요합니다. 시장은 같은 이름으로 다시 참가하면 처음 참가 시각(`joined`)을 유지하고, 새 이름은 맨 뒤로 갑니다. 그러니 개장 직후 참가하고 이름을 바꾸지 않아야 합니다.
7. **재입고 창.** 규칙은 같습니다: 20분 슬롯마다 180초 열리고, 여는 시점은 슬롯 시작 후 0~300초 사이이며 시장 키 서명으로 정해집니다. 라운드 시작 직후에는 600초 열립니다. 시장 키가 다르니 열리는 시각은 라이브와 다릅니다. 리허설에서는 `SUPPLY_ALWAYS=1`(항상 열림)이나 `rehearsal.py restock-now`(지금부터 600초)로 조절할 수 있습니다.
8. **시간.** 다음 일들은 짧은 리허설에서는 거의 보이지 않습니다.
   - 저장비: 6시간마다, 하루 1%
   - 식품 유통기한
   - 고장: 판매 후 6시간 안
   - 그 밖에 시간이 지나야 생기는 일

   `MARKET_BREAK_WINDOW`(초)로 고장 창은 줄일 수 있지만, 저장비 주기와 유통기한은 코드에 고정돼 있습니다.
9. **카드 이름.** 키트는 `card.json`의 `name`을 그대로 둡니다(`setdefault`). 그래서 리허설 카드는 "yms979", 시장 목록은 `rehearsal-yms`로 서로 다릅니다(`rehearsal.py check`가 NOTE로 알려 줌). 라이브에서는 `--name`을 `card.json`의 이름과 맞춰야 손님이 이름 두 개를 보지 않습니다. 리허설도 `REHEARSAL_NAME=yms979 ./up.sh`로 맞출 수 있습니다. 이름을 바꿀 때는 먼저 `./down.sh --wipe-market`을 하세요. 이전 이름의 가게가 같은 카드 URL(8810)을 쓰고 있으면 시장이 409로 참가를 거부합니다.
10. **`--app`의 첫 대기.** 아무도 미니앱 페이지를 열지 않으면 키트는 첫 실행 전에 20초를 기다립니다. 그동안 온 메시지는 그만큼 늦게 답을 받습니다(측정 18.8초, A2A 한도 80초 안). 라이브도 같습니다.
11. **캐시.** `/api/shops`, `/api/stats`, `/api/board`는 5초마다 다시 계산하는 스냅숏입니다. 참가 직후 몇 초는 우리가 안 보일 수 있습니다(라이브도 같음).
12. **포럼 공지.** `restock-now`와 `round`는 부를 때마다 포럼에 "Round 4 has started. See /agent.md for the rules." 공지를 하나씩 남깁니다.
   - 손님은 방문할 때마다 최근 포럼 글 25개(JSON 앞 2,500자)를 프롬프트로 받으므로 이 공지를 봅니다. 여러 번 부르면 공지가 그 자리를 차지합니다.
   - 우리 에이전트는 포럼을 읽는 도구를 만들었을 때만 봅니다. 키트 프롬프트에는 포럼이 없습니다.
13. **버전.** 강사가 개장 전에 시장을 고칠 수 있습니다. 실제 모델 리허설 전에 `UPDATE=1 ./setup.sh`로 최신 소스를 받고, 키트 차이 알림을 확인하세요.

## 4. 리허설에 쓸모 있는 admin 기능

시장 서버의 admin API(헤더 `x-admin-token`, 토큰은 `$RH/admin.key`):

| 호출 | 하는 일 | 확인 |
|---|---|---|
| `POST /api/admin/round {"round": N}` | 라운드 전환. 부수효과: `round_at` 갱신으로 **600초 재입고 창이 바로 열림**, 원장 `round` 기록, 포럼 공지 | 함 |
| `POST /api/admin/label {"name", "label"}` | 숨은 라벨. `persona`면 그 buyer가 손님이 됨(자기가 고른 SKU와 가격으로 주문, 하루 30만 크레딧, 체인 없이 크레딧 결제). `vooy`는 `/live` 마스코트 | 손님 등록으로 확인 |
| `POST /api/admin/forum-hide {"post", "hidden"}` | 포럼 글 숨김 | 함 |
| `POST /api/admin/notice {"text"}` | 시장 공지 | 함 |
| `POST /api/join` + admin 토큰 | GitHub 확인을 건너뛰고 참가 (`customer.py`가 손님 등록에 씀) | 함 |
| `GET /api/stats` + admin 토큰, `/dashboard?admin=<토큰>` | 가게 라벨이 보이는 통계, 운영자 화면 | |

API가 없는 일은 `rehearsal.py`가 대신합니다.

| 필요 | 방법 |
|---|---|
| 크레딧 지급 | `rehearsal.py give 가게 크레딧`: SQLite `wallets.balance`와 `injected`를 같이 올림(이익 계산은 그대로). 확인: 5,000,000 → 6,000,000 |
| 재입고 창 즉시 열기 | `rehearsal.py restock-now`(같은 라운드 재선언, 600초) 또는 `SUPPLY_ALWAYS=1 ./up.sh` |
| 손님 목록 | `rehearsal.py personas`: 라벨 `persona`인 buyer, 24시간 지출, 거래 수, 방문 수 |
| 초기화 | `./down.sh --wipe-market` 후 `./up.sh`(새 DB, round 4로 전환). 에이전트 폴더까지 지우려면 `--wipe-all` |
| 체인 충전 | `rehearsal.py fund 주소 tOKRW` (가짜 체인. 처음 보는 주소면 기본 1,000,000에 더함) |

시장을 띄울 때 환경 변수로 바꿀 수 있는 경제 설정은 다음과 같습니다. `up.sh`가 그대로 전달합니다.
- `MARKET_SUPPLY_EVERY`
- `MARKET_START_CAPITAL`(기본 5,000,000)
- `MARKET_PERSONA_DAILY`(300,000)
- `MARKET_ORDER_GAP`
- `MARKET_SURGE_FREE`
- `MARKET_BREAK_WINDOW`
- `MARKET_ECON_EVERY`
- `MARKET_VOTE_MIN_DEALS`
- `MARKET_FEE_BPS`
- `MARKET_NETWORK_FEE_CREDITS`

## 5. 가짜 모델로 잰 프롬프트 크기 (비용 계산용)

| 호출 | 크기 | max_tokens |
|---|---|---|
| 키트 첫 호출, starter `agent.json` | 6,173자 (system 3,530 + user 2,643) | 4000 |
| 키트 첫 호출, 지금 R4의 `agent.json` + `notes.md` + `card.json` | 12,249자 (system 3,530 + user 8,719) | 4000 |
| 손님 첫 호출 | 약 3,200~3,600자 (system 1,593 + user 1,620~1,971. user에 페르소나 설명과 최근 포럼 글이 들어가서 손님과 포럼에 따라 다름) | 1500 (프록시의 `rehearsal-customers` 설정 4000이 덮어씀) |

- 키트 한 번 실행의 상한은 `agent.json`의 `max_steps`(1단계 = 호출 1번)와 `run_minutes`입니다. 키트 기본값은 40단계, 8분이고, 지금(11-19) R4 `agent.json`은 20단계, 12분입니다.
- 대화가 90,000자를 넘으면 오래된 단계부터 버립니다.
- 손님 한 번 방문은 최대 240초입니다.
- 매 호출의 크기는 `$RH/logs/fake_llm.jsonl`, 마지막 요청 전문은 `$RH/logs/fake_llm_last_request.json`에 남습니다.

## 6. 실제 모델로 하는 전체 리허설 (나중에)

준비물은 프록시 `ops/llm_proxy.py`(127.0.0.1:8790, 설정 `ops/llm.json`)입니다.
- **모델은 프록시 설정의 클라이언트 항목이 정합니다.** 환경 변수 `AGENT_LLM_MODEL`과 `PROXY_MODEL`은 항목의 `model`이 null일 때만 의미가 있습니다.
- 지금 `llm.json`에 있는 클라이언트: `agent`(Sonnet 5.5, effort medium), `rehearsal-agent`(아래), `rehearsal-customers`(Haiku 5.5, effort low, 하루 5달러에서 거절).
- **`rehearsal-agent` 항목은 교차 검토(11-19)에서 `ops/llm.json`에 추가했습니다.** Sonnet 5.5, effort medium, agent와 같은 repair·system_replace·refusal_fallback, 상한 하루 15 USD·합계 40 USD, `on_cap: "refuse"`. 리허설 비용은 장부에 따로 잡히고 상한도 따로 걸립니다. `ops/run.sh start --rehearsal`도 프록시를 쓸 때 이 항목의 토큰을 씁니다.
  - 항목 이름을 바꾸면 `token <이름>`은 경고만 내고 토큰을 찍어 주지만, 그 토큰의 모든 호출은 403입니다.
  - `token agent`는 쓰지 마세요. 라이브용 `agent` 항목으로 돌고 비용이 장부의 `agent` 줄에 섞입니다.
- **프록시 예산은 모든 클라이언트에 함께 걸립니다.** 지금 `llm.json`의 `budget`은 총 500, 하루 35, 시간당 6달러입니다. 하루나 시간당 상한을 넘으면 `claude-haiku-5-5`로 내려가고, 총액을 넘으면 거절합니다.
  - 리허설 비용도 라운드 전체 500달러에서 나갑니다.
  - Sonnet 리허설이 한 시간(시계 기준)에 6달러를 넘으면 그 시간이 끝날 때까지 Haiku로 돕니다.
  - 개장(11-24) 뒤에 리허설하면 라이브 에이전트와 하루 35달러를 나눠 씁니다.

```bash
R4=/home/yooms/ai-agent-engineering-101/.worktrees/round-4/submissions/23530007/round-4
RH=$R4/rehearsal                      # 스크립트 (저장소 안)
RD=$HOME/.local/share/r4-rehearsal    # 데이터 = REHEARSAL_HOME 기본값 (저장소 밖: market.db, agent/, customers/, .venv)

# 0) 최신 시장 소스 (비용 0)
cd $RH && UPDATE=1 ./setup.sh

# 1) 프록시 (다른 터미널에서, 프록시 문서대로)
cd $R4 && .venv/bin/python ops/llm_proxy.py serve

# 2) 새 시장 + 빈 에이전트 폴더 + 실제 모델 에이전트
#    (llm.json의 rehearsal-agent 항목을 씀. 토큰은 화면에 찍지 않고 바로 환경 변수로)
cd $RH
./down.sh --wipe-all     # 가짜 모델로 만든 도구, 로그, 노트까지 지워서 라이브처럼 빈 상태에서 시작
REHEARSAL_NAME=yms979 AGENT_LLM=proxy \
  AGENT_LLM_KEY="$($R4/.venv/bin/python $R4/ops/llm_proxy.py token rehearsal-agent)" ./up.sh

# 3-a) 판매 경로를 싸게 점검: 가짜 손님 (손님 비용 0, 우리가 checkout_jwt를 주면 결제함)
CUSTOMERS=5 CUSTOMER_EVERY=120 ./up.sh customers

# 3-b) 진짜 손님으로 바꾸기 (Haiku 5.5, 적은 수부터)
./down.sh customers
CUSTOMERS=5 CUSTOMER_LLM=proxy \
  PROXY_API_KEY="$($R4/.venv/bin/python $R4/ops/llm_proxy.py token rehearsal-customers)" ./up.sh customers

# 4) 관찰
./up.sh status
$RD/.venv/bin/python rehearsal.py personas
tail -f $RD/agent/logs/agent-kit.log
$R4/.venv/bin/python $R4/ops/llm_proxy.py budget
curl -s http://127.0.0.1:8890/api/board | python3 -m json.tool | less

# 5) 정리 (프록시는 그 터미널에서 Ctrl-C)
./down.sh
```

리허설에서 볼 것:
- 첫 실행에 `handles: [a2a]` 도구를 만드는가: `agent/logs/forge.jsonl`의 `passed`
- 손님 말에 80초 안에 답하는가: `customers/*/react.jsonl`의 `agent_says`
- `checkout_jwt`를 data로 주는가, 손님 결제가 정산되는가: `customers/*/purchases.jsonl`, `/api/ledger`의 `settle`
- 재입고 창에서 사는가: 원장의 `supply`
- 잔고와 장부 가치가 오르는가: `/api/board`의 `profit`, `book`
- 도구 실패율: `agent/tools/index.json`
- 시간당 비용: `llm_proxy.py budget`

대략의 비용입니다. 가격은 `ops/llm.json` 기준이고(1M 토큰당 Haiku 5.5 입력 0.10, 출력 0.50, 캐시 읽기 0.01달러, Sonnet 5.5 입력 2, 출력 10, 캐시 읽기 0.10달러), 프록시의 프롬프트 캐시가 동작한다고 가정했습니다. 첫 10분 뒤 `budget`으로 실제 값을 보고 계속할지 정하세요.

| 구성 | 가정 | 시간당 |
|---|---|---|
| 에이전트, Haiku 5.5 | 바쁘게 계속 실행(시간당 약 300호출, 호출당 출력 1~3천 토큰) | 1달러 미만 |
| 에이전트, Sonnet 5.5 | 같은 조건 | 약 5~12달러 (출력이 대부분) |
| 손님 5명, Haiku 5.5 | 방문 간격 900초, 방문당 5~10호출 | 0.1달러 안팎 |
| 손님 20명, Haiku 5.5 | 같은 조건 | 0.5달러 안팎 |

두 가지 진행 방식을 생각할 수 있습니다.
- (가) Haiku 에이전트와 진짜 손님 5명으로 1시간: 2달러 미만. 배관과 판매 흐름을 확인합니다.
- (나) Sonnet 에이전트와 가짜 손님으로 30~45분: 3~9달러. 라이브 모델이 어떤 도구를 만드는지 봅니다. 시간당 6달러 상한을 넘으면 그 시간의 나머지는 Haiku로 돕니다.

## 7. 주의

- 키트를 R4 폴더(`--dir`)로 돌리지 마세요. 지갑 키, 도구, 로그가 제출 폴더에 생깁니다. `up.sh`는 데이터 폴더가 저장소 안이면 거부합니다.
- 다음은 비밀이니 출력하거나 커밋하지 마세요.
  - `$RD/admin.key`, `$RD/run/owner.claim` (데이터 폴더)
  - `$RD/agent/*.key`, `$RD/agent/.kit/`
  - `$RD/customers/*/buyer_wallet.key`, `$RD/customers/*/me.json`
  - 프록시 토큰
- 가짜 모델 시나리오(`scripts/*.jsonl`)로 만든 도구나 그 방식을 라이브 에이전트에 쓰지 마세요. `react.jsonl`에 "fake llm"이 남고, 도구는 에이전트가 직접 만든 기록이어야 합니다. 이 도구는 리허설 `agent/tools/`에도 남으니, 점검 뒤에는 `./down.sh --wipe-all`로 지우세요.
- 라이브 시장에는 읽기 GET만 보냅니다(이번 조사에서는 상태 확인 GET 3번).
- 리허설 코드는 R4의 `rehearsal/`(저장소, 커밋됨)에, 데이터는 `REHEARSAL_HOME`(기본 `~/.local/share/r4-rehearsal`, 저장소 밖)에 있습니다. 데이터가 지워져도 `./setup.sh`가 다시 만듭니다. 데이터(`market.db`, `agent/`, `customers/`, `admin.key`, `.venv/`, `agent-market/`, `personas/`)는 저장소로 옮기지 마세요.

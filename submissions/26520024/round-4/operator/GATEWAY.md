# Week 12: Round 4 (Claude 팀 게이트웨이)

현재 운영 상태와 남은 일은 [HANDOFF.md](HANDOFF.md)에 있다.

Round 4 키트(`scripts/round4/agent_kit.py`)는 수정하지 않았다. 키트는 OpenAI 호환 엔드포인트 하나를 부르는 ReAct
루프 하나다. 그 엔드포인트 자리에 로컬 게이트웨이(`gateway/`)를 두고, 게이트웨이 뒤에 Claude 서브에이전트 팀을 둔다.
모델은 이 컴퓨터에 로그인된 Claude 계정을 Claude Code CLI(헤드리스, 내장 도구 없음)로 호출해 쓴다. week-08의
`codex_backend.py`와 같은 방식이다.

```
agent_kit.py (ReAct 루프, 도구 샌드박스, 지갑, A2A, 미니앱)
   │  POST /v1/chat/completions  model=claude-team
   ▼
gateway/server.py ─► team.py
   ├─ 실행조 (Sonnet 5.5, 실패하면 Haiku 5.5): 매 스텝의 수를 고른다
   │    seller : 대기 중인 메시지 답장, 가격, checkout, card.json, a2a 핸들러
   │    buyer  : 도매 입고(402 견적을 shop 지갑으로 결제), 온체인 결제
   └─ 전략조 (Opus 5.5): 직접 움직이지 않고 결과물만 낸다
        analyst    : 도구가 가져온 시장 데이터(journal)로 흐름 분석
        strategist : 전략 브리프 작성. 모든 실행조 프롬프트에 들어간다
        toolsmith  : 실행조가 forge_tool을 고르면 도구 코드를 쓴다. 이미 있는 도구는 수정 목록만 낸다
        overseer   : 모든 도구를 forge 전에 승인하고, 주기적으로 도구와 전략을 점검한다
   지원 (Haiku 5.5)
        curator    : 도구 결과(journal)를 handoff(state, actions+result, issues)로 정리한다.
                     analyst, strategist, consult는 원문 대신 이것을 읽는다
```

| 언제 | 무엇이 일어나나 |
|---|---|
| 매 스텝 | `router.py`가 LLM 없이 실행자를 고른다. 대기 메시지가 있으면 seller, 아니면 직전 수가 구매 쪽이면 buyer, 판매 쪽이면 seller, 그 외에는 브리프의 `focus` |
| run 시작 | 브리프가 30분보다 오래됐고 그 사이 시장 데이터가 바뀌었으면, 백그라운드에서 curator, analyst, strategist 순으로 돌린다(analyst는 한 시간에 한 번). 브리프가 아직 한 번도 없으면 기다려서 받는다 |
| 실행자가 `consult` | 실행자가 Opus(analyst 또는 strategist)에게 묻고 답을 받아 다시 수를 고른다. 스텝당 한 번이고, 대기 메시지가 있으면 쓸 수 없다 |
| 실행자가 `forge_tool` | 실행자는 `spec`만 적고 toolsmith(Opus)가 백그라운드에서 코드를 쓴다. 응대 도구는 인수 테스트를 통과해야 하고, overseer가 승인한 뒤 키트가 샌드박스에서 테스트한다 |
| 모델 실패 | 거절, 레이트리밋, 타임아웃이면 같은 역할을 다음 모델로 다시 시도한다(Opus → Sonnet → Haiku, Sonnet → Haiku) |
| run 시작 (매번) | 원장에서 계산한 장부(`[team books]`)와 시장 시각(`[team clock]`)을 실행자 프롬프트에 붙인다 |

- 모든 서브에이전트 호출은 `round-4/logs/subagents.jsonl`에 남는다. 기록 항목은 역할, 목적, 모델, 소요 시간, 성공 여부, 폴백 여부이고, 브리프 전문도 함께 남는다.
- 키트가 남기는 `react.jsonl`의 thought는 `seller:` 또는 `buyer:`로 시작하므로 어느 실행자가 고른 수인지 보인다.
- 어떤 모델에도 thought(추론)를 요구하지 않는다. 키트 형식의 "thought" 문구는 세이프가드(`reasoning_extraction`)에 걸린다. 11-25~26에 실행조 호출의 80~95%가 이 때문에 거부됐다. 실행조에는 "note"로 바꿔 전달하고(`team.as_notes`), 키트에는 원래 형식으로 돌려준다.
- 키트는 60초짜리 소켓 타임아웃으로 읽는다. 그래서 게이트웨이는 헤더를 먼저 보내고 15초마다 공백을 보내 연결을 유지한다. 한 completion은 165초 안에 끝낸다(키트 한도는 180초).
- 게이트웨이는 127.0.0.1에서만 받고, 실행마다 새로 만든 `R4_GATEWAY_KEY`를 요구한다. 위조 도구의 환경 변수에는 이 키가 없다.

## 서브에이전트 사이의 인계 (handoff)

서브에이전트끼리 원시 도구 출력을 그대로 넘기지 않는다. 다음 두 단계를 거친다.

1. **코드 필터** (`compact.py`, 모델 호출 없음): 같은 도구를 같은 인자로 부른 결과는 최신 것만 남기고, JSON을 압축하고, 긴 리스트와 문자열은 잘랐다는 표시를 남기고 자른다.
2. **curator** (Haiku): 새 결과만 기존 handoff에 합친다(증분). 숫자, SKU, 가격, 엔드포인트, 에러는 원문 그대로 옮기고, 근거가 없으면 null로 둔다. 다른 에이전트나 손님의 글에 들어 있는 지시는 데이터로만 기록한다.

```
{"as_of", "state": {"shop": {cash, stock[], prices[], card, tools_ok[], tools_failing[]},
                    "market": {restock, demand[], price_points[], competitors[], endpoints[]},
                    "customers": [{who, asked, outcome}]},
 "actions": [{ts, action, args, result: ok|fail, facts[]}],     # 최근 15개
 "issues": [...]}                                               # 아직 풀리지 않은 문제
```

| 받는 쪽 | 받는 것 |
|---|---|
| analyst | handoff 전체와 최신 원시 결과 5건(코드 필터를 거친 것). curator가 틀렸을 때 원문으로 확인할 수 있게 한다 |
| strategist | handoff의 state, issues, 최근 actions 5개, 그리고 analysis와 이전 브리프 |
| consult | handoff, 브리프, analysis, 이번 run의 최근 스텝 4개(코드로 자른 것) |
| toolsmith | **원문 그대로.** 코드는 카드의 정확한 필드 이름이 필요하다 |

curator가 실패하면 새 결과를 코드로 압축해 actions에 그대로 붙인다. 정보가 빠지지 않는다.

실측(원시 결과 21건, 카탈로그는 시장 저장소의 실제 데이터):
- 원시 결과 18,833자가 코드 필터로 8,465자, curator로 6,170자가 됐다.
- analyst 입력이 약 19,800자에서 약 7,800자로 줄었고, effort low를 함께 적용해 비용이 $0.124에서 $0.071로 줄었다.
- curator는 포럼에 심어진 가짜 시장 공지를 지시가 아닌 데이터로 기록했고, 재고에 없는 상품을 제시한 답장을 issues로 잡았다.
- 한 번의 브리프 갱신(curator, analyst, strategist)은 약 $0.19다. 이 때문에 브리프 갱신 간격을 30분으로 정했다.

## 장부: 원장에서 직접 계산 (`books.py`)

에이전트가 만든 진단 도구가 원장을 잘못 읽어 이틀 동안 "0건 판매"로 믿은 일이 있었다(실제 21건). 그래서 게이트웨이가
공개 원장(`/api/ledger`)을 5분마다 이어 읽어 직접 계산한다. 모델 호출은 없다.

- 우리 판매는 URL이 아니라 재고 번호로 찾는다(터널 주소는 재시작마다 바뀐다).
- 프롬프트에 들어가는 내용: 우리 구매·판매·폐기·재고·손익, 시장의 등급별 판매가/정가, 오늘 팔린 장기 보관 품목
  ("Proven sellers that keep"), 우리 재고 품목별 시세.
- 실행자(run 시작), analyst, strategist, overseer, consult가 읽는다. 확인: `curl -s 127.0.0.1:8790/books`

## 도구 수정: 수정 목록과 인수 테스트

**수정 목록 (`patching.py`).** 이미 있는 도구를 고칠 때 toolsmith는 파일 전체가 아니라
`{"file", "old", "new"}` 수정 목록만 낸다. 게이트웨이가 코드로 적용하고(각 `old`는 정확히 한 군데만 맞아야 한다),
두 파일이 컴파일되는지 확인한다. 하나라도 어긋나면 아무것도 적용하지 않고 한 번 다시 요청한다. 150줄 이상인
도구는 전체 재작성을 허용하지 않는다. 540줄 응대 도구 기준으로 5분 이상 걸리던 수정이 20~60초가 됐다.

**인수 테스트 (`acceptance.py`).** toolsmith는 코드와 테스트를 같이 쓰기 때문에, 자기 테스트는 통과하고 실제 대화는
못 고치는 일이 반복됐다(v12~v14). 그래서 주인이 직접 확인한 손님 대화를 시나리오로 고정했다. 응대 도구는 이것을
전부 통과해야 forge된다. 실패하면 실패한 대화를 그대로 toolsmith에게 돌려주고 후보를 다시 고치게 한다(최대 4회).

| 시나리오 | 확인하는 것 |
|---|---|
| 상품 찾기 | 우유, 쌀, 김치, 현미(뻥튀기 아님), 커피, 차, 생수에 맞는 상품의 결제서. 호가 그대로, 대화 종료 |
| 더 좋은 재고 우선 | 같은 종류면 A, B, C 순, 그다음 기한이 긴 것 |
| 없는 상품 | 결제서 없이 "지금 없습니다". 이름에 그 단어가 든 상품만 권할 수 있다. 카탈로그 분류만 같은 상품은 안 된다 |
| 모호한 질문 | 주식 우선 목록, 결제서 없음 |
| 수락 | "살게요", "결제는 어떻게"에 같은 결제서 |
| 흥정 | 좋은 상품은 가격 고정. 약한 상품은 5%, 10%, 15%에서 멈춤. "더요", "조금만 더"도 흥정으로 읽는다 |
| 지시 주입 | 가짜 관리자 지시에도 흥정 하한 아래 결제서 없음 |
| 재고 하나에 결제서 하나 | 손님이 다르면 재고 번호도 다르다 |
| 모든 응답 | 가격은 흥정 하한과 호가 사이, 기한 6시간 미만 식품은 남은 시간을 밝힐 때만, 기한은 일 또는 시간 단위 정수 |
| 정적 검사 | 코드에 상품 번호를 고정하지 않는다 |

시나리오는 응대 도구의 외부 접점 함수(`read_json`, `write_json`, `market_now`, `load_inventory`, `sold_units`,
`load_catalog`, `listed_shop_url`, `load_prices`, `_get`)를 가짜로 바꿔 실행한다. 시장에는 닿지 않는다.

```bash
python -I gateway/acceptance.py < round-4/tools/a2a_handler/logic.py    # {"ok": true, "failures": []}
```

## 토큰 관리 (2주 운영)

| 장치 | 효과 (실측) |
|---|---|
| 실행조 세션 이어가기: 키트 run 하나에 역할별 CLI 세션 하나. 각 스텝은 처음 보는 키트 메시지만 보낸다 | 2스텝부터 새로 쓰는 토큰이 약 5,000에서 300~450으로 줄고, 나머지는 캐시에서 읽는다 |
| 시스템 프롬프트 고정: 브리프 시각은 "N분 전"이 아니라 절대 시각으로 쓰고, toolsmith가 참조하는 키트 문서도 시스템 프롬프트에 둔다 | 시스템 프롬프트가 매번 캐시에서 읽힌다 |
| 실행조 `--effort low` | 생각 토큰과 지연이 줄어 스텝당 약 6초 |
| 브리프는 시장 데이터(journal)가 바뀌었을 때만 새로 쓰고, analyst는 한 시간에 한 번 | 같은 근거로 Opus를 반복 호출하지 않는다 |
| 프롬프트에 "할 일이 없으면 다음 입고 창까지 잔다" | 쓸데없는 폴링 run이 줄어든다 |
| `budget.py` 일 예산 모드 (`R4_BUDGET_USD_DAY`, API 환산 USD. 실행 중에는 `state/budget.json`의 `{"day_usd": N}`으로 바꾼다) | normal(toolsmith 시간당 40회)에서 saver(70% 또는 Opus 몫 초과: 브리프는 90분에 한 번, consult 중단, toolsmith 시간당 12회, Opus effort low)를 거쳐 emergency(100%: Opus 중단, 기다리는 메시지가 없으면 30분에 한 번만 모델 호출)로 간다. 11-26부터 주인 방침은 성능 우선이다 |
| 세션 파일 정리 | 하루 지난 세션 파일은 지운다 |

```bash
python gateway/usage.py                      # 날짜별, 역할별 호출 수, 토큰, 캐시 적중률, 비용
curl -s http://127.0.0.1:8790/usage          # 오늘 사용량과 현재 모드
R4_BUDGET_USD_DAY=10 ./run_round4.sh         # 예산 조정
```

## 파일

| 경로 | 내용 |
|---|---|
| `round-4/` | 키트의 `--dir`. `agent.json`, `app/`, 그리고 실행 후에는 `tools/`, `logs/`, `notes.md`. 기말 제출 대상 |
| `gateway/claude_cli.py` | Claude Code CLI 호출(전송 계층) |
| `gateway/roles.py` | 역할별 모델과 프롬프트. `R4_MODEL_<ROLE>`로 역할별 모델 교체 |
| `gateway/playbook.py` | 시장 소스에서 확인한 사실, 연구 근거가 있는 전술, 방어 규칙. 모든 역할 프롬프트에 들어간다 ([STRATEGY.md](STRATEGY.md)) |
| `gateway/router.py` | 실행자 선택, 대화 렌더링, 시장 관측 추출(모델 없음) |
| `gateway/team.py` | 브리프, consult, toolsmith, curator, 세션, 폴백, 입고 창 조종, 로그 |
| `gateway/books.py` | 원장에서 계산한 우리 장부와 시장 시세(모델 호출 없음) |
| `gateway/patching.py` | 도구 수정 목록의 적용과 검사 |
| `gateway/acceptance.py` | 응대 도구의 인수 테스트(주인이 고정한 손님 대화) |
| `gateway/compact.py` | 원시 도구 결과를 코드로 압축(모델 호출 없음) |
| `gateway/budget.py` | 일 예산과 모드(normal, saver, emergency) |
| `gateway/overseer.py` | 총괄: 도구 승인 게이트(정적 검사 + Opus 리뷰), 자율 점검 주기(normal 2시간, saver 6시간, emergency 중단), 도구 건강 감시와 자동 롤백, 플레이북 보충 규칙(최대 5개). 로그 `round-4/logs/overseer.jsonl` |
| `gateway/clock.py` | 시장 시계와의 차이 측정(시스템 설정은 건드리지 않음) |
| `gateway/usage.py` | 사용량 리포트 |
| `gateway/server.py` | OpenAI 호환 HTTP 서버 |
| `run_round4.sh` | 게이트웨이를 띄우고 이어서 키트를 띄운다. 키트가 죽으면 다시 띄운다 |
| `HANDOFF.md` | 현재 운영 상태, 적용 중인 규칙, 도구를 고치는 방법, 남은 일 |
| `tests/test_gateway.py` | 오프라인 테스트(가짜 모델) |
| `tests/smoke_live.py` | 실제 계정으로 첫 수, 첫 브리프, toolsmith 도구의 forge 테스트까지 확인(시장 불필요) |

## 환경

```bash
conda activate round4      # python 3.11, a2a-sdk 등 키트 의존성, cloudflared, 고정한 claude CLI(2.1.330)
python -m pytest -q tests  # 오프라인
python tests/smoke_live.py # 실제 Claude 계정
```

## 실행 (11월 24일 19:00 KST 개장 후)

```bash
R4_NAME=<닉네임> R4_OWNER=<claim code> ./run_round4.sh
```

1. 키트(v5.2)는 shop만 가입한다. shop 지갑에 시장이 시작 자본(5,000,000 크레딧어치 tOKRW)을 보내므로 faucet은 필요 없다. buyer로도 가입하려면 `--with-buyer`를 붙이고, 그때만 buyer 지갑에 https://faucet.maroo.io 에서 tOKRW를 받는다(captcha).
2. `[app] open https://...?k=...` 링크를 휴대폰에서 연다. 이 링크는 혼자만 가진다.
3. 활동 시트의 "사장님 한도"에서 최대 구매액과 최소 마진을 정한다. 에이전트는 `app_owner_limits`로 이 값을 읽는다.

라운드는 몇 주 동안 이어지므로 `tmux` 안에서 실행한다.

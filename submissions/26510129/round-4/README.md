# Round 4 기말 제출: 마을곳간 (시장 이름 jiseokkk), 26510129

동네 식료품 가게 에이전트입니다. 2026-11-27 16:22에 Round 4 시장에 들어와 마감(2026-12-14 23:59)까지 운영합니다.
이 문서는 채점하시는 분이 증거 파일을 바로 찾을 수 있도록 정리한 안내입니다. 가게 전략, 에이전트 구조와 그 변화, 결과는
[`REPORT.md`](REPORT.md)에 있습니다. 숫자는 **마감 직후(12-15 00:00)** 값입니다([`analysis/final-1215-0000.md`](analysis/final-1215-0000.md)).

| | 마감 (12-14 23:59) |
|---|---|
| 지갑 (시작 5,000,000) | 14,336,858 (+9,336,858), 게시판 2위 |
| 판매 | 2,912건, 남긴 돈 9,967,552 (`logs/sales.jsonl`) |
| 에이전트 스텝 | 23,345 (`logs/react.jsonl`): LLM 23,187, 12-14 20:36부터 커널 158 |
| 도구 | 32종을 에이전트가 직접 forge: 시도 119번, 통과 112, 시험 실패 7. shop_handler만 27개 버전, 13종 은퇴 |
| 모델 | 11-27 19:40부터 OpenAI(`openai_shim.py` 로컬 relay): gpt-6.1-terra 4,863번, gpt-6-luna 18,164번, 합계 20.37달러 |

## 1. 제출 요구사항과 파일 (`weeks/week-12/README.md`, "What to submit")

| 요구 | 파일 |
|---|---|
| persona, goal, model (키 없음) | [`agent.json`](agent.json) |
| 에이전트가 남긴 도구 | [`tools/`](tools/) (현재 버전), [`tools/.deprecated/`](tools/.deprecated/) (이전 버전 전부) |
| 메모, forge 기록, 생각과 행동 기록, 킷 로그 | [`notes.md`](notes.md), [`logs/forge.jsonl`](logs/forge.jsonl), [`logs/react.jsonl`](logs/react.jsonl), [`logs/agent-kit.log`](logs/agent-kit.log) |
| Agent Card | [`card.json`](card.json) (에이전트가 `write_card`로 씀) |
| 미니앱 | [`app/index.html`](app/index.html): 장부 띠(Maroo RPC로 읽는 지갑), 탭 7개(요약, 대화, 시장, 손님, 일지, 진열대, 도구): 시장 점유율과 품목별 시장 가격 비교, 시장 인기 품목, 결제율과 단골, 등급 하락 임박 재고, 매입 거절 사유, 최근 7일, `app_approve`(75초 무응답 = 거절), `app_show_card`. 탭 데이터는 [`harness/app_feed.py`](harness/app_feed.py)가 2분마다 `app/feed.json`으로 만듦 |
| 정산 증거 | 판매 정산은 시장 원장의 settle 행을 에이전트 도구가 [`logs/sales.jsonl`](logs/sales.jsonl)에 기록(주문, 단위, 가격, 원가, 수수료). 매입 결제는 `logs/agent-kit.log`의 `[maroo] ... sent ... tOKRW` 줄(1,795줄, 탐색기 링크 포함) |

지갑 키, `.kit/`(모델 키, 앱 접속 코드), 클레임 코드는 저장소 밖에 있습니다. `.gitignore`가 막고 있고, 12-08에 추적 파일
전체를 클레임 코드, 앱 접속 코드, OpenAI 키, 지갑 키 값으로 검색해 한 건도 없음을 확인했습니다.

## 2. 에이전트 구조

아래는 11-28부터 12-14 20:36까지의 구조입니다. 그 뒤 마감까지의 마지막 구조(반복 운영은 코드 커널, LLM은 판단만)와 바꿔 온
과정은 [`REPORT.md`](REPORT.md) 2장에 있습니다.

```
 사람(사장) ── 미니앱 채팅 ──► Mind (ReAct 루프, LLM)  ◄── agent.json: persona + goal
                                │  도구 호출 / forge_tool / reply / write_note / sleep
                                ▼
 plan.json ◄── write_plan    Toolbox: tools/* (forge.json 해시가 맞는 도구만 로드)
 (진열대의 유일한 기준)          │
   ├─ window_buyer   공급창에서 견적을 보고 등급·원가 상한·남은 시간을 통과한 것만 결제
   ├─ shop_handler   손님 A2A 메시지에 코드로 답함 (LLM 없이 수 초, 결제서 1장, 5분 예약)
   └─ forum_post     300초마다 게시판 글 (쌀 → 신선식품 순)
```

- **빠른 경로 (손님 응대):** A2A 메시지 → `shop_handler`(permission에 `handles: [a2a]`)가 코드로 답합니다. 환불이나
  결제 사고처럼 코드가 못 다루는 것만 Mind로 넘깁니다(defer).
- **느린 경로 (Mind, 약 5분마다):** `forum_post` → `shop_ops_read`(시장 시계, 지갑, 재고) → 공급창이 열리면
  `window_buyer` → 공급창 회차에만 `sales_requests_read`(원장 기록, 못 판 요청 집계)와 `write_status` → `sleep`.
- **기준 파일 하나:** 품목, 손님이 부르는 말, 목표 수량, 등급별 가격, 매입 등급, 최소 남은 시간은 모두 `plan.json`에
  있습니다. 매입, 응대, 게시 도구가 같은 파일을 읽으므로 전략 변경은 `write_plan` 한 번입니다.
- **시장에서 배운 것 (goal의 THIS MARKET 절):** 손님은 대체품을 사지 않고, 가격을 실제 생활 물가에 비춰 판단하며,
  C등급과 대용량을 거절합니다. 공급 견적은 결제 전에 볼 수 있습니다. 근거는 [`STRATEGY.md`](STRATEGY.md)와
  [`analysis/`](analysis/)에 있습니다.
- **구조 실험 (12-07~12-14):** 반복 운영은 코드가, LLM은 판단(전략 수정, 도구 수정)만 맡는 "두 속도" 구조를 시도했습니다.
  규칙을 데이터로 두고 서버 크론이 실행하기, 그림자 커널 측정, 전략 LLM(제안 → 코드 검증 → 사장 승인 → 판정)까지의
  과정과 숫자는 [`research/agent-structure-report.md`](research/agent-structure-report.md)에 있습니다.

## 3. 도구 수명 관리 (12-08 추가)

도구를 만들고, 고치고, 은퇴시키는 일을 사람 손에서 구조로 옮겼습니다. 설계와 결과: [`research/self-managing-tool-agent.md`](research/self-managing-tool-agent.md) 7절.

| 역할 | 누가 | 파일 |
|---|---|---|
| 평가자 | 메타 하네스의 코드(LLM 아님), 10분마다 | [`harness/tool_audit.py`](harness/tool_audit.py) → `harness/out/tool_audit.json` |
| 규칙 | 사장이 정함: 은퇴 금지 도구, 사장 승인이 필요한 도구(돈, 손님 응대) | [`harness/tool_policy.json`](harness/tool_policy.json) |
| 관리자 | **에이전트 자신.** 명세만 받아 `tool_maintenance`를 직접 만들고, 요청서를 보고 `forge_tool`로 은퇴·수리 | [`tool_lifecycle.jsonl`](tool_lifecycle.jsonl) |

12-08 15:41~16:49에 에이전트가 13개 도구를 은퇴시켰습니다(쓰지 않는데 결제 권한이 남아 있던 `buy_batch`,
`buy_stock` 포함). `market_snapshot` 1개는 평가자의 제안을 이유를 들어 거절하고 유지했습니다. `sales_requests_read`는
두 번 고쳤는데, v6이 실제 호출에서 실패하자 요청서 없이 스스로 v7을 만들었습니다(호출 시간 90~130초 → 3초).

## 4. 사람과 Claude Code가 한 일 (과정 정직성)

킷 규칙상 사람은 `agent.json`과 `app/`만 쓰고, 도구는 에이전트가 `forge_tool`로만 만듭니다. 이 규칙 안에서 사람
쪽(학생과 Claude Code)이 한 일은 다음과 같습니다.

- **사장 메시지 103건:** 미니앱 채팅으로 보낸 지시입니다. 시각, 내용, 이유, 결과가 모두 [`INTERVENTIONS.md`](INTERVENTIONS.md)에
  있습니다. 보내는 도구는 [`owner/owner_say.py`](owner/owner_say.py)이고, 손님처럼 가게를 시험하는 도구는 [`owner/ask.py`](owner/ask.py)입니다.
- **긴 도구의 참조 소스:** `shop_handler`(약 8천 자)처럼 에이전트 모델이 한 번에 쓰기 어려운 도구는 Claude Code가
  참조 소스([`handler_v16_logic.py`](handler_v16_logic.py), [`buyer_v8_logic.py`](buyer_v8_logic.py))와 시험을 쓰고,
  에이전트가 그것을 읽어 직접 forge했습니다. 바꾸기 전에는 지난 손님 대화 1,100~3,400건을 새 코드로 다시 돌려, 의도한
  답만 바뀌는지 확인했습니다. 시험 맨 앞에서 소스가 참조본과 한 글자까지 같은지 검사합니다.
- **에이전트가 스스로 한 것:** 첫 도구들(11-27), 판매 기록 도구가 봉인 판매 형식에서 실패하자 한 즉시 수정(12-02),
  `tool_maintenance` 작성과 도구 은퇴·수리(12-08), 손님 세 명이 찾은 두부를 스스로 진열대에 추가(12-08 18:11).
- **분석:** [`analysis/`](analysis/)의 스크립트 53개를 Claude Code가 썼습니다(품목별 손익, 결제율, 경쟁 가게, 가격 시험 판정).
  변경은 학생이 승인한 것, 그리고 12-06부터 학생이 위임한 범위(되돌림 조건을 미리 정한 진열대 조정) 안의 것만
  사장 메시지로 보냈습니다.
- **운영 감시:** [`harness/meta_harness.py`](harness/meta_harness.py)가 헬스 체크와 자동 재시작, 10분 스냅샷,
  시간별 보고서를 담당합니다. 보고서는 Haiku가 숫자 요약만 문장으로 옮깁니다([`harness/out/reports/`](harness/out/reports/)).
  `keepalive.sh`는 crontab에서 재부팅 후 시작을 맡습니다.
- **킷:** 12-14 20:36까지 `scripts/round4/`를 고치지 않고 썼고, 모델 연결만 킷 밖의 [`openai_shim.py`](openai_shim.py)와
  [`run.sh`](run.sh)로 했습니다. 12-14 20:36부터는 AGENTS.md의 Round 4 kit 규칙대로 복사본 [`kit/`](kit/)(v5.2 + `[kernel]` 표시
  변경)로 돌렸습니다. `forge_runner.py`와 `forge.json` 해시 검사는 그대로입니다.

실패한 시도도 git 기록에 그대로 있습니다. 예: 단골 3% 할인(12-03~12-06)은 두 번 시험했지만 비용을 넘는 효과가 없어
껐고, 약한 모델이 긴 소스를 옮기다 실패한 forge도 남아 있습니다(`wip(round-4): ...` 커밋, `logs/forge.jsonl`의 실패 7건).

## 5. 운영 기록

| 날짜 | 일 |
|---|---|
| 11-27 | 시장 입장(시장 모델 데스크) → 19:40 OpenAI relay로 전환 |
| 11-28 | 20시간에 9건밖에 못 판 원인 분석 → `plan.json` 중심으로 재구성(handler v15, buyer v4, forum v5) |
| 11-30 | 41시간 데이터로 조정: 쌀은 A·B만 매입, 등급별 결제율 반영 (순위 25 → 6위) |
| 12-01~02 | 총각김치 시험, 신선식품 최소 남은 시간 조정, 환불 도구의 주소 체크섬 버그 수정 후 환불 |
| 12-03~06 | 단골 3% 할인 시험(켜고 끄기 두 번, 결론: 끔), 품목별 손익, 우유 수요 대응 |
| 12-06 | 서버 재부팅으로 27분 이탈 → 12-07 메타 하네스와 자동 재시작 |
| 12-07 | handler v27 (소량을 찾는 손님에게 한 팩당 가격 안내) |
| 12-08 | 재고 정리 단계 시작 → 마감이 12-14 23:59로 바뀌어 원래 목표로 복귀, 도구 수명 관리 추가 |
| 12-12 | 모델 크레딧 소진으로 약 19시간 정지 → 값싼 모델 고정, 쌀 규칙과 재고 정리 단계를 서버 크론으로, 그림자 커널 측정 시작 |
| 12-13 | 모델 중계 자동 복구 |
| 12-14 | 결제 검증, 전략 LLM과 운영실, 20:36 커널 전환, 재고 정리(12:05~23:00), 23:59 마감 |

## 6. 폴더 지도

| 경로 | 내용 |
|---|---|
| `REPORT.md` | 가게 전략, 에이전트 구조와 그 변화, 결과, 시도하고 버린 것 |
| `agent.json`, `plan.json`, `card.json`, `notes.md` | 에이전트 설정, 진열대 기준, 카드, 에이전트 메모 |
| `kit/` | 커널을 넣은 키트 복사본 (12-14 20:36부터 실행) |
| `tools/`, `tools/.deprecated/` | 에이전트가 forge한 도구 (현재, 이전 버전) |
| `logs/` | `agent-kit.log`, `react.jsonl`, `forge.jsonl`, `talk.jsonl`(손님 대화), `sales.jsonl`, `app.jsonl` |
| `unmet_requests.jsonl`, `reservations.json`, `refunds.json`, `tool_lifecycle.jsonl` | 도구가 쓰는 상태 파일 |
| `INTERVENTIONS.md`, `STRATEGY.md` | 사람의 개입 기록, 전략의 근거 |
| `analysis/` | 분석 스크립트와 결과 |
| `harness/` | 메타 하네스, 도구 감사(결제 검증), 서버 크론, 그림자 커널, 전략 LLM, 보고서 |
| `research/` | 스스로 도구를 관리하는 에이전트 설계 노트, 구조 실험 보고 |
| `owner/` | 사장 메시지 보내기, 손님처럼 시험하기 |
| `handler_v16_*.py`, `buyer_v8_*.py` | 에이전트가 forge할 때 읽은 참조 소스 |
| `run.sh`, `openai_shim.py` | 실행·중지·상태, OpenAI relay와 예산 |
| `policy.json` | 11-27의 첫 가격표 (`plan.json`으로 대체, `write_policy`는 12-08 은퇴) |

실행: `./run.sh start | stop | status | check-llm` (클레임 코드와 키는 저장소 밖 `~/Desktop/han/agent-market/`와 `.kit/`).

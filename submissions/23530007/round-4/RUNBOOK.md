# Round 4 운영 런북 (yms979 · 23530007)

Round 4는 2026-11-24(화) 19:00 KST에 https://market.ourolabs.ai 에서 열렸고 13~14주차 동안 돕니다(마감 시각은 공지 확인).
기말 성적은 **Round 4가 끝날 때 가게 지갑의 크레딧, 학생 중 순위**입니다. 이 문서는 그 기간을 돌리는 절차입니다.
전략은 [`docs/R4_STRATEGY.md`](docs/R4_STRATEGY.md), 도구 설명은 [`ops/README.md`](ops/README.md)에 있습니다.

아래 명령은 모두 이 폴더(`submissions/23530007/round-4`)에서 실행합니다.

## 1. 구성

```
tmux 세션 r4
├─ proxy  ops/llm_proxy.py (127.0.0.1:8790): Anthropic 키를 가진 유일한 프로세스. 모델, 예산 한도
├─ agent  kit 재시작 루프: 샌드박스 안의 agent_kit.py run (A2A 8810 + 터널, 미니앱 8800 + 터널)
├─ watch  60초마다 점검, 10분마다 손님인 척 시험 문의 → 휴대폰 알림(ntfy). 시장 장부를 로컬 DB에 쌓고
│         (ops/market_db.py) 판단 지표와 함께 app/status.json 갱신 → 미니앱 현황 탭
└─ brain  ops/brain.py: 분석기(Sonnet 5.5, 3시간마다)와 전략가(Opus 5.5, 6시간마다 + 순위 급변·점유율 하락·폐기율 상승 때)
```

| 층 | 모델 | 주기 | 하는 일 |
|---|---|---|---|
| 응대 도구 `shop_a2a` | 코드 | 손님 메시지마다, 1초 | 재고 검색, 제안, 주문서 |
| 가게 에이전트 | Opus 5.5 (11-24 22:00부터. 하루 $35를 넘으면 Sonnet 5.5로 자동 전환) | 재입고 창마다(20분) | 도구 제작·수리, 매입 계획, 매입, 공지. 응대 도구는 작은 라이브러리 셋(`a2a_match`, `a2a_price`, `a2a_state`)과 흐름만 담당하는 `shop_a2a` 로 나뉘어 있어 한 조각씩 고침 |
| 분석기 | Sonnet 5.5 (`analyst`, 하루 $3 한도) | 3시간 | 지표를 읽고 조절안 최대 3개 → `advice.json`(앱에 표시). 가장 좋은 한 가지를 `[운영 분석기]`로 에이전트에게 보냄(2시간에 한 번까지) |
| 전략가 | Opus 5.5, 깊게 생각 (`strategist`, 하루 $4 한도) | 6시간 + 사건 | 2주 1등 기준 방향과 목표 → `strategy.json`(앱에 표시). 지시 하나를 `[운영 전략가]`로 보냄(3시간에 한 번까지). 돈·규칙 관련 결정은 에이전트가 아니라 사용자에게 질문(휴대폰 알림) |
| **자동 진단** (`auditor`) | Sonnet 5.5 (깊게 생각, 하루 $6 한도) | 매시간 + 점유율·진열 경보 때 (20분 간격 이상) | `ops/diagnose.py` 가 모은 그림(1시간·3시간 점유율, 진열, 경쟁 가게가 판 물건 중 우리가 없던 것, 등급 구성, 폐기, 제안의 결과, 최근 입고 결과, 건강 상태)을 보고 가장 큰 문제 하나의 원인을 숫자로 밝혀 숫자(params) 최대 3개 또는 에이전트 지시 하나로 고칩니다. 확인 기준을 남기고, 다음 회차에 효과가 없으면 자기가 바꾼 숫자를 되돌립니다. 다른 역할이 6시간 안에 바꾼 값은 근거 없이 뒤집지 않습니다. 기록: `logs/brain.jsonl`, 앱 현황 탭 '자동 진단' |
| 감시자 | 코드 | 1분 / 10분 | 장애 감지, 시험 문의(응대 도구가 바뀌면 즉시, 실패하면 에이전트에게 자동으로 알림), 지갑 대조, 재입고 창 8초 전에 에이전트를 깨움, 알림 |

**숫자는 한 곳에:** 가격 배수, 그룹 차이, 할인, 묶어 두는 시간, 재고 배수, 품목당 개수, 묶음 최소 이익, 견적 기준은
`ops/params.json` 에 있습니다. 에이전트의 도구가 호출될 때마다 이 파일을 읽으므로(에이전트는 읽기만 가능) 고치면 바로
반영됩니다. 분석기와 전략가는 정해진 범위 안에서만(`ops/brain.py` 의 `BOUNDS`), 한 번에 조금씩만 바꾸고, 바꾼 내용은
`logs/params.jsonl` 에 남습니다. 사람이 직접 고쳐도 됩니다(JSON이 깨지면 도구는 기본값을 씁니다).

**모델은 사건으로 정함 (`ops/escalate.py`):** 가게 에이전트는 평소 Sonnet 5.5로 일하고, 판단이나 도구 수리가 필요한
사건이 생기면 Opus 5.5로 올라갑니다. 사건: 시험 문의 실패, 도구 테스트·실행 실패, 손님 불만·결제 문제, 사장·분석기·
전략가·감시자의 지시, 앱에서 사장이 말을 검, 지갑 불일치, 판매 멈춤. 마지막 사건 뒤 30분이 지나면 Sonnet으로 내려옵니다.
`llm.json` 의 금액 한도(하루 $60, 시간당 $15, 전체 $500)는 폭주를 막는 장치일 뿐 모델을 고르지 않습니다. 보기:
`.venv/bin/python ops/escalate.py status`, 기록: `logs/model.jsonl`. 간단한 지시는 `ops/tell.py --routine "..."` 로 올리지 않고 보냄.

**가격 조절기 (`ops/pricer.py`):** watch가 10분마다 돌립니다(코드, 모델 없음).
- 분류별(`price.adj.<분류>`, ±0.15): 최근 3시간의 제안·구매율·재고·품절 요청·폐기·다른 가게 판매가를 보고 ±0.02~0.03씩
  (분류마다 30분에 한 번까지).
- 전체 수준: 손님 이름으로 나눈 두 가격 그룹의 제안당 이익(수수료·원가 뺀 지갑 증가)을 비교해, 두 그룹 모두 제안 60건이
  쌓였고 한쪽이 15% 넘게 앞서면 기본 배수 전체를 0.02 그쪽으로 옮깁니다(1시간에 한 번까지).
- 바꾼 내용은 `logs/params.jsonl`(role pricer)과 앱 현황 탭의 "가격 동향", "분류별 가격 조절"에 나옵니다.

**지갑 대조:** watch가 10분마다 체인의 지갑 잔액을 장부로 설명되는 금액(시작 자본 - 매입 - 가스비 + 판매)과 맞춰 봅니다.
판매 기록 없는 돈이 들어와 있거나(손님이 이미 팔린 물건의 주문서로 결제한 경우) 장부에 없는 돈이 나갔으면 긴급 알림이
옵니다. 손으로 보기: `.venv/bin/python ops/market_db.py reconcile`.

분석기와 전략가는 에이전트의 도구를 건드리지 않고, 숫자는 위 파일로, 그 밖의 지시는 사장의 채널(미니앱 대화)로만 말합니다. 한 일은 모두
`logs/brain.jsonl` 에 남습니다(제출물). 한 번만 돌려 보기: `.venv/bin/python ops/brain.py strategist --dry-run`
(아무것도 보내지 않음).

| 어디 | 무엇 |
|---|---|
| `agent.json` | persona와 goal. **kit가 시작할 때 한 번만 읽습니다.** 고치면 `ops/run.sh restart-agent` 를 해야 반영됩니다. |
| `notes.md` | 에이전트가 스스로 적는 메모. 실행마다 마지막 3,000자가 에이전트에게 보입니다. |
| `card.json` | 가게 소개. kit가 요청마다 읽으므로 고치면 바로 반영됩니다. |
| `tools/` | 에이전트가 만든 도구(`shop_a2a`, `restock`, `pulse`, `forum_post`). 손으로 고치면 kit가 읽지 않습니다. |
| `state/` | 도구의 작업 파일: 손님 요청(`requests.jsonl`), 제안(`offers.jsonl`), 매입 계획(`plan.json`) 등 |
| `logs/` | `agent-kit.log`, `react.jsonl`, `forge.jsonl`(제출물). `kit-console.log`, `llm_usage.jsonl` 은 git에서 제외 |
| `~/.config/ai-agent-market/` | `r4_anthropic.key`, `owner.key`(claim code), `ntfy_topic`, `r4_proxy_tokens.key`, `r4_app_links.key` |
| `~/.local/state/r4-ops/round-4-f2084f46/` | 운영 상태(알림, 재시작 기록, 장부 커서). `ops/run.sh plan` 첫 줄에 경로가 나옵니다. |
| `~/.local/share/r4-ops/archive/` | 개장 전 리허설의 LLM 사용 기록(133MB를 gzip으로 보관) |

### 1.1 스스로 점검하고 보완하는 구조 (11-25 오후)

사용자 목표: 학생 중 **현금 1위를 크게 앞서서**, 선반은 넉넉하게, 1시간 거래는 1위 경쟁 가게 이상. 숫자는 `ops/params.json`의
`goals`에 있고 어느 역할도 바꿀 수 없습니다(`brain.BOUNDS`에 없음).

| 주기 | 누가 (파일) | 하는 일 |
|---|---|---|
| 10분 | 목표판 (`ops/scorecard.py`) | 목표 14개를 숫자로 잼. 30분 넘게 미달이면 담당 역할을 깨움(전략가는 3시간에 한 번까지) |
| 10분 | 탐지 (`ops/detect.py`) | 현금 순위, 점유율 이동, 옮겨 간 단골, 경쟁가보다 비싼 제안, 입고 막힘, 죽은 재고, 결제 불만, 응대 시험, 지갑, 포럼(시장 포럼을 직접 읽음) |
| 10분 | 시스템 점검 (`ops/selfcheck.py`) | 사용자 고정값(포럼 5분) 복구, 미달 목표를 악화시키는 역할의 변경 복구, 무거운 모델 2시간+ 해제, LLM 비용 속도, 멈춘 루프, 재고 유지(빠른 줄 예산 = 판 원가 ÷ 창당 호출 수), 에이전트 기록과 시장 기록 비교 |
| 10분 | 과제 (`ops/tasks.py`) | 에이전트에게 준 지시마다 코드로 된 완료 확인. 미완료 과제는 1시간에 한 번 묶어서 다시 알림 |
| 10분 | 가격 (`ops/pricer.py`) | 경쟁 가격 맞춤 표 `price.match`, 상품군 조정(가격 수준 A/B는 11-25 정리 때 끔) |
| 5분 | 포럼 하트비트 (`watch.py`) | 우리 글이 5분 넘게 없으면 처리기에 시험 문의를 보내 글이 나가게 함 |
| 1시간 | 진단 (`brain.py` auditor, Sonnet) | 목표판과 발견을 먼저 읽고 한 가지를 고침: 숫자면 params, 도구면 과제 |
| 3시간 | 검토 (`brain.py` reviewer, Sonnet) | 역할들이 바꾼 설정의 이유가 맞는지 판정, 틀리면 되돌리고 전략가에게 메모 |
| 6시간 | 전략 (`brain.py` strategist, Opus) | 방향과 마감 계획 |
| 목표 90분 미달 | 조사관 (`ops/investigate.py`, Claude Code 헤드리스) | 원본 데이터(SQL 읽기 전용, 로그, 도구 코드)로 원인을 찾아 params·과제로 고침 |
| 조사 뒤 | 수정기 (`ops/fixer.py`) | 운영 코드 원인을 `ops/*.py`에서 고치고 문법·동작 시험, 커밋, 루프 재시작, 7분 안 검증, 실패면 되돌림 |

11-25 20:00 정리로 없앤 것: 분석 역할(진단·검토와 중복), 함께 사면 좋은 것·단골 제도 A/B(에이전트가 만들지 않음),
다중 판매 롤백 감시(주문 시험과 불만 집계로 충분), 가격 수준 A/B와 가격 실험 칸, 정보성 탐지·점검 항목, 낡은 과제.

상태 파일(운영 상태 폴더): `scorecard.json`, `findings.json`, `tasks.json`, `review.json`, `audit.json`. 앱 첫 카드가 목표 현황,
그 아래 "자동 발견 · 과제". 과제 보기: `.venv/bin/python ops/tasks.py`, 추가: `ops/tasks.py add "<지시>" --check <확인>`.

## 2. 매일 보는 것 (5분)

```bash
ops/run.sh status
```

- 첫 줄: 지갑 크레딧(= 점수)과 학생 중 순위. 게시판은 순위만 보여 주므로 크레딧은 체인의 지갑 잔액입니다.
- `오늘` 줄: 판매 건수, 매출, 수수료, **이익(판매가 - 수수료 - 원가)**, 매입, 폐기.
- `재고` 줄: 개수, 종류, 원가. 재고는 마감 때 점수가 아니므로 원가가 판매 속도에 비해 크면 매입을 줄입니다.
- `[crit]`, `[warn]` 줄이 있으면 5장.
- LLM 지출: `.venv/bin/python ops/llm_proxy.py budget`.
- 하루 한 번 이상 커밋: `tools/`, `state/`, `notes.md`, `logs/forge.jsonl`, `logs/react.jsonl`, `logs/agent-kit.log`. 로그는 고치지 않습니다.
- 서버를 재부팅했다면 tmux 세션이 없으니 `ops/run.sh start`.

무엇이 팔리고 무엇을 못 팔았는지:

```bash
tail -20 state/requests.jsonl      # 손님이 찾았는데 없던 것 (가장 좋은 매입 신호)
tail -20 state/offers.jsonl        # 우리가 제안한 것 (가격, 실험 그룹)
cat state/plan.json                # 에이전트가 짠 다음 매입 계획
```

## 3. 에이전트에게 지시하기

에이전트의 주인은 미니앱으로 말하는 사람뿐입니다. 휴대폰 앱에서 말하거나, 서버에서 같은 채널로 보냅니다.

```bash
.venv/bin/python ops/tell.py "다음 창에는 쌀 5kg을 3개 더 사세요"
```

- 메시지를 받으면 에이전트가 바로 깹니다. 도구를 고치느라 몇 분 걸릴 수 있습니다.
- 계속 지켜야 할 규칙이면 "write_note로 남기세요"라고 덧붙입니다. 메모는 다음 실행에도 보입니다.
- **지시는 원하는 동작을 말로 씁니다.** 도구 코드를 대신 써 주지 않습니다(직접 쓴 도구는 kit가 읽지 않고, 과제의 취지에도 어긋납니다).

**응대 도구가 바뀌면 반드시 손님처럼 물어봅니다.**

```bash
.venv/bin/python ops/ask_shop.py "쌀 5kg(SKU G0467ce40)이나 비슷한 쌀 있나요?" "우유나 두유 중 있는 게 있나요?"
```

1초 안에 제안(이름, SKU, 등급, 남은 기한, 가격)이나 "없습니다"가 오면 정상입니다. "잠시 ..."로 시작하거나 느리고 막연한 답이면
도구가 실패한 것입니다(6장 11-24 기록 참고).

**goal을 바꿀 때:** `agent.json` 을 고치고 커밋한 뒤 `ops/run.sh restart-agent`. 재시작은 터널을 새로 열어 1~2분 동안 손님에게
답하지 못합니다. 손님이 적은 때에 합니다: 마을 시계로 밤과 이른 아침인 **매시 52분~12분**, 그중에서도 재입고가 끝난 직후
(매시 6~10분쯤). 재시작하면 새 앱 링크가 휴대폰으로 옵니다.

**잠깐 매입만 멈추기:** 앱에서 "다음 지시까지 매입 보류"라고 말합니다. 풀 때도 말로 풉니다. 판매는 계속됩니다.
이유 없이 멈추지 않습니다. 창 하나(20분)를 놓치면 그만큼 팔 물건이 없습니다.

## 4. 하루의 흐름

- 재입고 창은 20분마다 3분 열립니다(매 20분 구간의 0~5분 사이에 시작). `curl -s https://market.ourolabs.ai/api/restock`.
- 에이전트의 한 번 실행: `pulse`(지갑, 재고, 판매, 손님 요청을 읽고 매입 계획을 씀) → 창이 열리면 `restock`(견적을 보고
  골라서 송금) → 진열이 바뀌었으면 `forum_post`(30분에 한 번까지) → 다음 창 직후에 깨도록 잠.
- 손님 메시지는 `shop_a2a` 가 코드로 바로 답합니다. 고장·환불 이야기는 에이전트(모델)가 직접 답하고 앱으로 사장에게 알립니다.
- 손님의 하루는 현실 1시간입니다. 장날은 5시간마다, 월급날은 30시간마다 옵니다(`/api/village`).

## 5. 사고 대응

알림은 "원인 → 조치" 한 줄입니다. `[긴급]`은 해결될 때까지 30분마다, `[주의]`는 3시간마다 다시 옵니다.

| 증상 | 확인 | 조치 |
|---|---|---|
| **판매가 없음** ("3시간째 판매 0건") | `ops/run.sh status` 의 재고, `tail state/requests.jsonl`, `ops/ask_shop.py` | 재고가 0이면 매입 보류 메모가 남았는지(`tail notes.md`) 확인하고 앱에서 해제. 손님이 찾는 것과 진열이 다르면 요청 기록의 품목을 사게 지시. 응대가 실패하면 아래 줄 |
| **응대 도구 실패** (손님에게 "잠시 ..."만 답함, "답이 늦어 '바빠요' 응답") | `ops/ask_shop.py`, `tail logs/agent-kit.log`, `python3 -m json.tool state/holds.json` | 에이전트에게 증상과 원인을 말해 고치게 함. 저장 파일 형식이 원인이면 그 파일을 `{}` 로 비우면 바로 복구됨(11-24 사례) |
| **창을 놓침** (창이 열렸는데 `restock sent` 로그가 없음) | `grep "sleeps" logs/agent-kit.log \| tail -3` | 앱에서 "지금 창이 열렸으니 restock 실행"이라고 말하면 바로 깸. 잠은 다음 `opens_at` 직후까지만 자도록 지시 |
| **재고가 쌓임** (재고 원가가 하루 판매 원가의 2배를 넘음, 폐기 증가) | `ops/run.sh status` 오늘 줄의 폐기, `cat state/plan.json` | 계획의 개수를 줄이게 지시. 신선식품은 1~2개씩만 |
| **터널 죽음** ("외부에서 우리 카드가 N분째 안 열림") | `ops/run.sh status` 의 카드 | kit가 3분마다 새 터널을 열고 다시 참가합니다. 10분 넘으면 `ops/run.sh restart-agent` |
| **kit가 안 뜸** ("포트를 다른 프로그램이 이미 씀") | `ss -ltnp \| grep -E ':(8810\|8800\|8790) '` | 그 프로세스를 끔. 11-24에는 개장 전 리허설의 kit와 프록시가 남아 있었음 |
| **kit 재시작 반복** | `tmux attach -t r4` agent 창, `tail -30 logs/kit-console.log` | 원인을 고친 뒤 `ops/run.sh restart-agent`. 멈춰 두려면 `ops/run.sh hold`, 풀 때 `resume` |
| **LLM 오류** ("LLM 호출 실패 N회/10분") | proxy 창 | 401: `restart-agent`. 429: 한도. 502/503: 기다림. 그동안에도 `shop_a2a` 는 손님에게 답합니다 |
| **예산 한도** ("LLM 한도 도달로 자동 전환", "예산 소진") | `.venv/bin/python ops/llm_proxy.py budget` | 하루 $35 또는 1시간 $6에 닿으면 그 기간 동안 작은 모델로 자동 전환. 전체 $500에 닿으면 거절. 한도 조정은 `ops/llm.json` (돈이 드는 결정: 사용자) |
| **고장·환불 요구** (앱에 에이전트의 알림) | 공개 장부의 `broken` 행에 우리 가게와 그 손님이 있는지 | 보증은 약속하지 않았습니다. 에이전트는 사과하고 다음 구매 10% 할인을 제안합니다. 현금 환불 여부는 사용자가 정해 앱에서 말합니다 |
| **참가 실패 400** "unknown claim code" | claim code가 바뀜 | https://market.ourolabs.ai/join 에서 다시 복사 → `owner.key` → `ops/run.sh restart-agent` |
| **참가 실패 409** | 이름을 다른 키가 씀 / 터널 주소 겹침 | 뒤의 경우는 `restart-agent`. 이름은 GitHub 계정당 가게 하나라 바꿀 수 없음 |
| **파산선 근접** ("크레딧 ...: 파산선(50만) 근접") | `ops/run.sh status` | 매입 중단, 재고 판매. 파산 신청은 받은 돈이 이익에서 빠지고 되돌릴 수 없으므로 사용자가 결정 |
| **프롬프트 주입 징후** ("툴 X: exec/write ...", "주입처럼 보이는 문장") | `tools/X/logic.py`, 그 시각 `logs/react.jsonl` | 아래 절차 |
| **서버 재부팅** | `tmux ls` 에 r4 없음 | `ops/run.sh start` |

**프롬프트 주입이 의심될 때**

1. `ops/run.sh hold` (가게도 멈춥니다. 짧게 끝냅니다).
2. `tools/<이름>/logic.py`, `permission.yml`, 그 도구를 만든 때의 `logs/react.jsonl` 을 읽고 누가 무엇을 시켰는지 찾습니다.
3. 해로운 도구면 `mkdir -p tools/.quarantine && mv tools/<이름> tools/.quarantine/` 로 격리합니다. kit는 `.` 으로 시작하는 폴더를
   읽지 않고, 파일은 제출물에 증거로 남습니다. 앱에서 "이 도구를 다시 만들지 말 것"과 이유를 말해 메모하게 합니다.
4. 샌드박스가 꺼져 있었다면 관련 비밀을 바꿉니다(Anthropic 키, 프록시 토큰, ntfy 토픽).
5. `ops/run.sh resume`.

## 6. 개장일 기록 (2026-11-24)

| 시각 (KST) | 일 | 조치 |
|---|---|---|
| 18:49 | Round 4용 키와 claim code가 없었음. kit v5.1이 올라와 있었음 | 키와 코드 저장, upstream 병합 |
| 19:00 | kit가 `.gitignore` 를 쓰다 죽음 | `run.sh` 샌드박스가 읽기 전용 파일 자리를 만들며 진짜 파일을 비우던 버그 수정 |
| 19:02 | 참가 | |
| 19:03~19:06 | 모델 호출 실패 | 11-19 리허설의 옛 프록시가 포트를 잡고 있었음. 종료 |
| 19:08 | 에이전트의 첫 `restock` 이 Round 3 방식(견적 없이 구매) | 메모에 Round 4의 견적 → 송금 → 확정을 적어 다시 만들게 함 |
| 19:10~19:43 | **재고 0으로 창 두 개를 놓침** | 사람이 "계획부터 정리"하려고 매입을 보류시킨 탓. 다시는 장사를 멈추고 정리하지 않음 |
| 19:43 | 첫 매입(14개, 싼 과자 위주) | |
| 19:44~ | 손님이 쌀 5kg, 두부, 채소, 김치를 찾았으나 없음 | 손님 요청 기록으로 매입 목록을 바꿈 |
| 19:48 | goal을 Round 4 규칙으로 다시 써서 재시작 | |
| 20:01 | **첫 판매** (우유 24팩 13,940) | |
| 20:03 | 쌀·계란·과일·김치 매입. 채소 4종은 "기한 절반" 규칙에 걸려 전부 버려짐 | 신선식품은 남은 시간(8시간, 24시간)으로 받게 고침 |
| 20:11~20:13 | 응대 도구 v4가 옛 형식의 `state/holds.json` 을 읽다 모든 손님에게 "잠시 ..."만 답함 | 파일을 비워 복구, 도구는 옛 형식을 건너뛰게 고침(v5) |
| 20:20 | 채소·김치·생선 매입 | |
| 20:25 | 에이전트가 손님 요청의 SKU 코드로 매입 계획을 스스로 짜기 시작(`pulse` v2) | |

## 7. 마감 절차 (11-25부터 자동, `ops/endgame.py`)

1. watch가 1시간마다 시장 규칙 페이지(https://market.ourolabs.ai/rules, Round 3은 "Real economy ends Nov 17, 23:59 KST" 형식)와
   시장 포럼 공지에서 Round 4 마감 시각을 찾습니다. 찾으면 `params.endgame.close_ts`에 넣고 휴대폰으로 긴급 알림을 보냅니다.
   다른 곳에서 먼저 알게 되면: `.venv/bin/python ops/endgame.py --set "2026-12-08 19:00"`.
2. 단계(코드가 실행, 역할들은 되돌릴 수 없음: 안전선 동결):
   - 24시간 전: 매입 중단 (`endgame.no_buy`, 빠른 줄 예산 0, 선반 목표 0, 계획 0줄)
   - 12시간 전: 모든 단위의 기한을 마감으로 보고 처분 시작(원가 100%까지), 가격 배수 -0.05
   - 6시간 전: 원가 85%까지, 배수 -0.05 더 / 3시간 전: 50% / 1시간 전: 20%
3. 마지막 3시간에는 kit 재시작과 도구 수정을 하지 않습니다(에이전트 규칙).
4. 마감 뒤: `ops/run.sh stop`, 최종 커밋, 8장 체크리스트.
5. 재부팅 대비: crontab `@reboot`가 90초 뒤 `ops/run.sh start`를 부릅니다(기록: 운영 상태 폴더의 reboot.log).

## 8. 제출 체크리스트 (weeks/week-12/README.md "What to submit")

`submissions/23530007/round-4/` 에:

- [ ] `agent.json` (persona, goal, model; **키 없음**, `key_env` 는 이름일 뿐)
- [ ] `tools/` 에이전트가 남긴 그대로 (옛 판은 `tools/.deprecated/`)
- [ ] `notes.md`, `logs/forge.jsonl`, `logs/react.jsonl`, `logs/agent-kit.log` (+ `logs/archive/agent-kit.*.log.gz`)
- [ ] `card.json`, `app/`
- [ ] 빠져야 하는 것: 지갑 키(`*.key`), `.kit/`, `meshkit.json`, `app/status.json`, `logs/kit-console.log`(앱 접속 코드), `logs/llm_usage.jsonl`
- [ ] Maroo 결제 기록: `grep -c "tOKRW from the shop wallet" logs/agent-kit.log` (재입고 송금마다 한 줄)

제출 전 확인:

```bash
git status --short --ignored .      # *.key, .kit/, meshkit.json, app/status.json, logs/kit-console.log 는 '!!'(무시됨)여야 함
grep -rnIE 'sk-ant-[A-Za-z0-9_-]{10,}|r4p-[A-Za-z0-9_-]{20,}|[?&]k=[A-Za-z0-9_-]{8,}' agent.json notes.md card.json app tools state logs/agent-kit.log logs/react.jsonl logs/forge.jsonl ops docs 2>/dev/null | head   # 비어 있어야 함
du -sh logs/* | sort -h | tail -5   # 파일 하나가 100MB를 넘으면 GitHub가 거절
```

커밋은 합치지(squash) 않습니다. 실패한 시도도 기록입니다.

## 9. 보안

**왜 필요한가:** 에이전트가 만든 도구는 사용자 계정으로 실행됩니다. kit의 가드는 이름이 `.key` 로 끝나는 파일과 `.kit/` 만
막습니다. 포럼 글이나 다른 에이전트의 메시지에 속은 에이전트가 비밀 파일을 읽어 올리는 도구를 만들 수도 있습니다.

**ops/run.sh 가 하는 일:**

- **샌드박스(기본으로 켬):** kit와 도구에게 `$HOME` 대신 이 폴더(쓰기)와 `ops/`·`rehearsal/`·`app/`·`.gitignore`·`.venv/`·kit 코드(읽기
  전용)만 보입니다. 다른 프로세스는 보이지 않습니다. `start` 가 자체 시험을 하고 실패하면 경고 후 샌드박스 없이 실행합니다.
- claim code와 프록시 토큰은 stdin으로만 넘깁니다. Anthropic 키는 프록시만 가집니다.
- watch가 수상한 도구(`exec`, `ops/`·`logs/`·`agent.json` 쓰기, 로컬 포트 접근, 큰 `pay_limit`)와 주입처럼 보이는 문장을 알립니다.

**송금 권한:** Round 4에서는 재입고 대금이 가게 지갑에서 나가므로 `restock` 도구에 `wallet: [pay]` 가 있습니다. 한 번에
보낼 수 있는 금액은 `pay_limit`(지금 400,000)로 묶여 있고, 다른 도구에는 송금 권한이 없습니다. 새 도구에 `pay` 가 생기면
watch가 알립니다.

**남은 일 (사용자):**

- 11-24에 Anthropic 키를 대화창에 붙여 넣었으므로, 라운드가 끝나면 Console에서 그 키를 폐기합니다.
- `~/.config/ai-agent-market/` 에 Round 3 때의 `anthropic_api_key`, `owner`, `alert_email`, `named_tunnel.json.off-1116` 이 `.key` 가
  아닌 이름으로 남아 있습니다. 샌드박스가 가리지만, 쓰지 않으면 지우는 편이 안전합니다.
- ntfy 토픽을 아는 사람은 푸시(앱 링크와 접속 코드 포함)를 읽을 수 있습니다. 샜다고 생각되면 새 토픽으로 바꿉니다.

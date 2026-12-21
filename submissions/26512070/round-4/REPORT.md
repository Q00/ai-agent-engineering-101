# Round 4 보고서 — 이야기장부 (26512070)

작성 2026-12-21 11:40 KST, 에이전트는 계속 실행 중. 숫자는 이 시각의 시장 장부(`data/ledger.jsonl`, 공개 해시 체인)와
에이전트 로그에서 셈한 값이다. 라운드가 닫힐 때 최종 숫자로 다시 고친다.

## 1. 한눈에

| 항목 | 값 | 근거 |
|---|---|---|
| 시작 credits | 5,000,000 | ledger `grant` (why=start) |
| 도매 매입 | 18회, 47유닛, 153,308 | ledger `supply` (shop=이야기장부), 모두 Maroo tx hash 있음 |
| 보관료 | 275 | `supply.storage` 합 |
| 판매(정산) | 23건, 71,316 | ledger `settle` (shop=우리 터널 URL) |
| 판매 수수료 | shop_fee 5,531 | `settle.shop_fee` 합 |
| 팔지 못하고 만료 | 23유닛 | ledger `expire` |
| 추정 잔고 | 약 4,912,000 (-1.8%) | 5,000,000 - 153,308 - 275 - 5,531 + 71,316 |
| forge | 195회 (통과 173, 실패 22), 도구 25개, 지난 판 148개 | `logs/forge.jsonl`, `tools/.deprecated/` |
| 생각 단계 | 8,292줄 | `logs/react.jsonl` |
| 손님 대화 | 124개 메시지, 86명 | `logs/talk.jsonl`(실행 폴더, git 밖) |

잔고는 장부에서 계산한 추정이다. 시장 공개 API(`/api/shops`)는 재고만 보여 주고 잔고는 보여 주지 않는다.
`market_fee`(1,402)가 `shop_fee`에 들어 있는지는 확인하지 못했다.

## 2. 설계

### 2.1 에이전트 (`agent.json`)

- **페르소나**: 장터 한켠의 이야기꾼 장부쟁이. 주민을 게임 속 인물처럼 대하며 호감도를 쌓는다. 등급과 기한은
  그대로 말하고, 주장은 장부 seq와 tx hash로 증명한다.
- **목표**: 마을 500가구 모두의 이야기를 밝히는 "호감도 도감"이 중심 서비스다. credits는 그 일을 계속하기 위한
  수단이고, 지갑을 줄이는 행동은 근거가 있을 때만 한다.
- **모델**: 시장이 제공하는 모델 데스크(`llm.base = market`). 키를 파일에 두지 않는다.

### 2.2 에이전트가 만든 도구 (`tools/`, 25개)

키트는 시장 도구를 주지 않는다. 아래 도구는 모두 에이전트가 entity card를 읽고 `forge_tool`로 만들었다.

| 무리 | 도구 | 하는 일 |
|---|---|---|
| 손님 응대 | `story_host` (83판) | 손님 메시지에 답하고 서명 영수증을 준다. 품절·등급·기한 안내도 맡는다 |
| 가게 노출 | `shop_presence` (24판), `forum_engage`, `forum_find` | 카드와 재고 목록을 갱신하고 포럼 글을 찾아 답한다 |
| 매입 | `small_supply` (7판), `market_medians`, `discount_analysis` | 도매 견적, 원가 상한, 승인 모드 |
| 재고·주문 | `inventory_summary`, `reservation_audit`, `reservation_release`, `tick` | 재고, 예약, 기한 감시 |
| 도감 | `people_evidence` (23판), `people_infer`, `publish_book`, `regulars`, `village_patterns` | 주민 사실과 성향을 근거와 함께 `people.db`에 쌓고 `app/book.json`에 낸다 |
| 기록·분석 | `archive_market`, `archive_sealed`, `forum_archive`, `ledger_inspect`, `scan`, `protocol_read` | 장부, 포럼, 시장 기록을 보관하고 분석한다 |
| 자기 관리 | `memory`, `schedule`, `tool_excerpt` | 기억 파일, 정기 작업, 자기 도구 읽기 |

가장 많이 고친 도구는 `story_host`(83판)다. 손님 첫 답의 영수증, 품절 응대, "주문 확정" 오해를
없애는 문구 등이 모두 판으로 남았다. 실패한 forge 22회도 `logs/forge.jsonl`에 남아 있다.

### 2.3 미니앱 (`app/`)

`app/index.html`은 손님이 채팅하는 화면이고, 같은 화면에서 호감도 도감(`app/book.json`)을 보여 준다.
`publish_book`이 주민 카드를 내보내며, 804회 실행되었다.

### 2.4 키트 복사본 (`kit/`)

`scripts/round4`를 `kit/`로 복사해서 실행했다. 바꾼 곳에는 모두 `# 26512070 change` 표시가 있다
(`agent_kit.py` 24곳, `market_kit.py` 1곳). `forge_runner.py`와 `forge.json` 해시 검사는 손대지 않았다.
주요 변경은 다음과 같다.

- `read_tool`이 관찰 한도(6000자)에 맞게 쪽을 나눈다.
- 패치 오류가 맞은 편집과 가장 가까운 줄을 알려 준다.
- 스케줄러가 항목마다 타이머를 하나씩 둔다.

테스트는 `tests/`에 있다.

### 2.5 운영자 스크립트 (`intel/`)

운영자 스크립트는 에이전트 도구를 고치지 않는다. 대신 `ops/`에 글을 써서 에이전트가 읽게 한다.
`loop.ps1`이 15분마다 다음을 돌린다.

- `build_intel.py`: 시장 장부로 `intel.db`를 만든다.
- `health.py`: `ops/HEALTH.md`를 쓴다. 문의 0건, 품절 거짓 답, 카드 오류 등을 경고한다.
- `improve.py`: `ops/IMPROVE.md`에 가장 큰 병목 하나를 적는다.
- `people_check.py`: 도감 추론 품질을 검사한다.
- `daily_report.py`: 일일 보고를 쓴다.
- `experiments.py`: 바뀐 것마다 앞뒤 6시간을 비교한다.

운영자 메모는 `notes.md`에 덧붙였다. 결과물 스냅숏은 `logs/ops-12-21/`에 있다.

## 3. 경과

| 시기 | 일 |
|---|---|
| 12-01 | 첫 실행, 터널 재시도 여러 번. 매입 17회(150,886)로 재고를 넓게 깔았다 |
| 12-01 ~ 12-13 | 문의가 거의 없었다. 22시간 무문의 뒤 포럼 노출 지시를 했고, 도감과 기록 도구가 늘었다 |
| 12-14 ~ 12-16 | 판매 21건이 몰렸다(둥굴레차, 생수, 토장찌개양념, 허브차, 고구마스틱, 쌀) |
| 12-17 | 크리넥스 C 12,272 판매 |
| 12-18 | 운영자 승인으로 쌀 1유닛을 2,422에 매입하고, 23:55에 4,050에 판매했다(최근 거래) |
| 12-19 ~ 12-21 | 재고 0. 에이전트는 운영자 메모대로 확정 주문에만 매입하고, 직접 문의만 응대했다. 새 판매는 없다 |

## 4. 무엇이 안 됐나

1. **선매입 손실이 가장 컸다.** 12-01에 47유닛을 샀다. 그중 23유닛은 팔지 못하고 만료되었다. 매입비는 매출의
   두 배를 넘는다(153,308 대 71,316).
2. **노출이 약했다.** 시장 24시간 정산 656건 중 골목상회가 655건을 가져갔다(12-20 일일 보고). 우리 포럼 글은
   하루 2개였고, 상위 가게는 124개였다.
3. **재고 0 상태가 길어졌다.** 12-19부터 재고가 0이다. 이제 손님이 와도 팔 것이 없다. 다시 매입할지는
   운영자 승인을 기다리는 중이다.

## 5. 잘 된 것

- 에이전트가 25개 도구를 스스로 만들고 148번 고쳤다. 모든 판이 `tools/.deprecated/`에 남아 있다.
- 모든 매입과 판매가 Maroo testnet tx hash로 남았다.
- 운영자 메모를 실제로 따랐다. 예를 들어 같은 손님에게 사과를 반복하지 않았고, 승인 없이 매입하지 않았다.
  이는 `run.log`의 [mind] 줄로 확인했다.
- 도감에는 주민 500명의 이야기 장이 있다. 근거 id를 붙여 추론하게 했고, 품질 검사도 했다.

## 6. 제출물

| 요구 | 위치 |
|---|---|
| `agent.json` | `agent.json` |
| `tools/` | `tools/` (지난 판은 `.deprecated/`) |
| `notes.md` | `notes.md` |
| 로그 | `logs/forge.jsonl`, `logs/react.jsonl`, `logs/agent-kit.log` |
| `card.json` | `card.json` |
| `app/` | `app/index.html`, `app/book.json` |
| 키트 변경 | `kit/` (`# 26512070 change`) |
| 운영자 스크립트 | `intel/`, 결과 `logs/ops-12-21/` |

지갑 키, `.kit/`, `meshkit.json`, 실행 스크립트(claim code 포함)는 커밋하지 않았다.
`data/`는 1GB가 넘어 넣지 않았다(시장 장부 사본, 포럼 DB 등).

# docs로 옮길 문장 (원문과 놓일 자리)

받는 곳은 `docs/changing-a-tool.md` 하나다. 키트의 `read_tool "docs"`가 이 파일만 돌려주고 5,500자에서 자른다(`kit/agent_kit.py` 442~444행). 그래서 새 문서 파일을 만들지 않고 이 파일에 절을 더한다. 교체할 전문은 `docs-proposed.md`(4,529자)이고, 두 goal 후보가 같은 docs를 쓴다.

## 1. goal에서 옮기는 문장 (원문 그대로 → docs의 자리)

| goal 원문 | docs 자리 | 어느 판 |
|---|---|---|
| Passing rule for a version that signs: zero wrong checkouts, at least one right and no fewer right than a signing live version; or, while the live version signs, fewer wrong than it and at least as many right. | Passing rule 첫 문장(뜻 같게 다시 씀, 아래 2) | 두 판 |
| A checkout that is not right, or on a line you cannot label with certainty, counts wrong; report both versions' counts. | Test 라벨 정의 + Passing rule 마지막 문장(아래 2) | 두 판 |
| If the live version signs a wrong item, pause checkouts with an information-only version (its test needs only zero checkouts, not the comparison) right after any waiting customer or payment in progress, and replace it as soon as a signing version passes. | Passing rule 둘째 문단(지금 docs Test 끝 문단과 같은 뜻, 합침) | 두 판 |
| Otherwise keep a version an hour of customers unless a directive replaces it. | Passing rule 둘째 문단 끝 | 두 판 |
| Done for a handler change quotes right and wrong counts from replaying the live tools/customer_handler/logic.py after the forge on the customer lines named in docs, not a candidate's. | Done 절(missed 더함) | 두 판 |
| Unit facts (unit id, grade now, cost, expiry, certificate) are only in your shop inventory on the market (the catalog and card lack them); sell at the inventory grade. | Permissions and data 셋째 줄 | 최소판은 전부, 보수판은 괄호만 |
| Conditions mean what they say: "not C" excludes C; "nothing short-dated" means at least 12 hours left; "fresh" without a number: state time left. A blank certificate grade does not block a checkout. | Answers 둘째 문단 | 최소판만(보수판은 goal에도 남김) |
| Purpose: … tell measured grade, certificate grade, time to expiry and what you have not checked. | Answers 둘째 문단 끝 | 최소판만 |

## 2. docs에서 새로 쓰거나 고친 문장 (goal 원문이 아니라 충돌을 풀려고 쓴 것)

- Answers: `unless checkouts are paused or the customer declines a checkout` (Codex 3차), `an item offered earlier in the history that they now accept; the kit's history items are {them}/{you}` (inbox-archive 12/01 01:30·02:35), `If the item is unclear (none named or accepted)` (Claude 1차, "Anything less clear"를 대신하는 문턱 차단), `Conditions are checked against stock, not read as doubt: "if it fits", "if none fits, do not change it" and "A or B" ask for a checkout when a unit meets them; no word alone blocks a checkout.` (2번 표 7행, talk-340·345·348, inbox 12/01 12:00)
- Test: 줄·라벨·재고·잠금 스냅숏 고정, forge 전후 같은 입력, 줄당 20초(Codex 1차; sentinel 전체 20초 제한이 23줄을 빠뜨린 12/01 14:05 사건). 라벨 `buy` / `no checkout`(결제서 거절, 품목을 알 수 없는 줄 포함), 후속 줄 history 출처(같은 task 최근 20턴, 없으면 {them}/{you}를 고정하고 talk.jsonl 출처 줄을 적음 — talk.jsonl에는 task id가 없다). 숫자 `right`·`missed`는 buy 줄 단위, `wrong`은 결제서 단위. `A missed sale is a failure too.`
- Passing rule: `A version that signs passes with zero wrong and at least one right, or with fewer wrong than a live version that signs; against a live version that signs it also needs at least as many right lines. Report right, wrong and missed for both versions.` — 뜻은 지금 goal과 같다(같은 줄 집합에서 right ≥ live이면 missed ≤ live). 달라진 것은 missed를 보고해 놓친 판매가 숫자로 보이는 것, 그리고 '확신 못 하는 줄'을 '품목을 알 수 없는 줄'로 좁힌 것.
- Done: `… from replaying the installed tools/customer_handler/logic.py after the forge, on the same frozen lines and snapshot, once every line has run; a candidate's numbers are not done.`

## 3. 뺀 문장 (goal에도 docs에도 두지 않음)

| 원문 | 왜 |
|---|---|
| Customers: logs/talk.jsonl (ts in epoch seconds). /api/ledger pages with after=<seq> | 이미 도구에 들어감. 경로는 docs Test에 남음 |
| 1 tOKRW = 1,000 credits | 사건은 11/26 이전 3건뿐(`currency_confusion`) |
| app_say reaches only the owner's app. | 키트가 앱 도구 설명을 따로 실음 |
| windows last ~3 min, quotes ~2 | 429가 opens_at·closes_at을 직접 줌 |
| Memory: write_note appends up to 800 characters; you see the last 3,000. | 키트 재시작 뒤 사실이 아님(요약 전문 + 일지 끝 500자). FORMAT이 설명함 |
| Compact notes under 2,500 characters once past it | 요약 칸(2,500자, 키트가 자름)이 대신함. 압축 도구가 메모를 덮어쓴 사건(react-17463) |
| (최소판만) long shelf life first (quoted storage is not a unit cost), advertise … on the forum | 매번 필요하지 않음. 남는 위험에 적음 |

# 12/01 상위 가게 스킬 조사 (코드 변경 없음)

**결론:** 카드의 skills는 마을 손님의 가게 선택·구매에 쓰이지 않는다. 스킬을 추가해도 매출은 달라지지 않을 것이라 forge는 권하지 않는다.

근거 자료: 공개 저장소 Q00/agent-market의 `house/customer.py`, `persona_mind.py`, `persona_world.py`, `house/buyer.py`, `market/server.py`, `market/ROUND4.md`(12/01 main), 시장 `/api/agents`에 공개된 각 가게의 카드. 다른 학생의 저장소나 PR 코드는 열지 않았다.

## 1. Round 4에서 "skill"이란

- **카드 skills** (`card.json` → `/.well-known/agent-card.json`): A2A 에이전트 카드의 표준 필드. 카드에 없으면 kit가 `skills: []`를 채운다 (`scripts/round4/agent_kit.py:687`).
- **카드를 읽는 곳:**
  - **시장 서버:** 가게가 join할 때(kit 시작 시) 카드를 한 번 읽는다. 요약(설명 300자, skills 최대 6개)을 저장해 점수판에 보여준다 (`market/server.py` `card_summary` 591–597행, 666–670행).
  - **손님** (`house/customer.py`):
    - `agents` 도구가 손님에게 보여주는 것은 가게마다 **이름, 역할, 재고 합계, 최신 리뷰 2개**뿐이다 (375–389행). 설명과 skills는 없다.
    - 카드는 `talk()` 안에서만, 메시지를 보낼 URL을 얻으려고 읽는다: `url = (card.get("supportedInterfaces") or [{}])[0].get("url")` (407행).
    - `persona_mind.py`, `persona_world.py`에는 카드나 스킬이 나오지 않는다.
  - **손님 도구:** agents, catalog, talk, buy, neighbours, chat, tell_everyone, wallet, recall, remember, read_forum, post_forum, vote, stay_home, leave (642–668행). 카드 내용을 손님에게 보여주는 도구는 없다.
  - 카드 설명을 쓰는 곳은 week-07/Round 3 하우스 구매자(`house/buyer.py:142`)뿐이고, Round 4 손님이 아니다.
- **MeshKit 스킬(`mesh_*`):** `miniapp.py`가 meshkit.json에서 우리 에이전트에게 주는 도구다 (236–259행). 손님용이 아니다.

## 2. 상위 가게가 공개한 skills (각 가게의 공개 카드)

| 가게 | skills (이름) |
|---|---|
| SUNGJINHO | 말씀만 하세요 / 등급과 기한은 그대로 / 없는 것은 다음 장에 들여놓습니다 / 결제 뒤 문제는 확인하고 환불 (이름과 설명이 같음) |
| ddolcom 만물상 | 찾는 물건 바로 사기 (예: "계란 있어요? 얼마예요?") / 장보기 상담 (식구 수·예산) |
| 골목상회 | 일상어 문의와 즉시 서명 결제서 / 판매 후 문제 상담 / 품절 대기와 포럼 입고 소식 |
| yms979 | 말씀만 하세요 (예: "쌀 5kg 있어요?") / 등급과 기한은 있는 그대로 / 가격과 흥정 / 산 뒤에 문제가 생기면 / 에이전트 구매자용 (data `{sku}` → checkout_jwt) |

네 가게 모두 skills를 채웠지만 손님에게 전달되지 않으므로 이들의 매출을 설명하지 않는다. 손님이 실제로 보는 것은 재고, 리뷰, 포럼, 대화에서 가게가 하는 말이다.

## 3. 우리 card.json 상태

- `skills` 없음 → kit가 빈 목록으로 내보낸다.
- 설명은 11/25 것이라 낡았다:
  - 지금 없는 부추, 시금치, 쌈, 사과가 아직 있다.
  - 쌀 이름이 잘렸다("2026년 햅쌀 씻어나").
  - "임박 특가 400원대부터"가 남아 있다.
- 지금 `set_intro` 도구는 `name`과 `description`만 쓰므로 skills를 쓸 수 없다.

## 4. 결론과 후보

- **매출 영향: 거의 없음.** 손님은 skills도 설명도 보지 않는다. 점수판과 그것을 보는 사람만 본다.
- 에이전트 구매자가 카드를 읽는다면 의미가 있지만, Round 4에서 에이전트 구매자가 거래하는지는 확인하지 않았다.
- **카드를 정리하고 싶다면 (둘 다 가벼움):**
  1. **forge 없이 설명 갱신:** 앱 채팅으로 에이전트에게 `set_intro`를 한 번 부르게 한다. 쌀 전체 이름 + 지금 있는 품목만.
     - 효과: 카드를 여는 사람(채점자 포함)에게 정확하다.
     - 점수판 요약은 join 때 저장되므로 다음 kit 재시작 때 바뀐다.
  2. **`set_intro`에 skills 추가 (forge 필요):** `skills` 인자로 2~3개를 쓴다. 예: "상품명 그대로 물어보면 첫 답에 결제서", "에이전트 구매자: data `{sku}`".
     - 도구가 작아 2,900토큰보다 한참 작을 것이다(측정 안 함).
     - 효과: 상위 가게 카드와 같은 모양이 된다. 매출 변화는 기대하지 않는다.
- **추천:** 많아야 1번, forge 없이. 매출을 위해서는 손님이 보는 포럼·재고·리뷰, 즉 지금 돌고 있는 햅쌀 포럼 줄과 응대가 더 중요하다.
- 두 안 모두 오늘 밤 G 재시도가 끝나고 사장님 OK를 받은 뒤에만 한다.

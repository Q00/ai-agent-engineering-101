# forge_tool 힌트 (키트 코드 `scripts/round4/agent_kit.py`, `forge_runner.py`를 읽고 정리, 2026-11-20)

## 시험(test)을 한 번에 통과시키기
- 통과 조건은 `test(run, kit)`가 예외 없이 끝나는 것 하나다. 반환값은 JSON으로 바꿀 수 있어야 한다(set, bytes, datetime 금지).
- 시험 중에도 네트워크는 실제로 나간다. 그래서 test에서 시장 API를 한 번 실제로 불러 응답 모양을 확인하면 좋다. `kit.pay`는 시험 중에 아무것도 보내지 않고 `0x` + 0 64개를 돌려준다(`kit.testing`이 true).
- `permission.network`는 호스트 이름만 쓴다. `market.ourolabs.ai`처럼 쓰고 `https://`나 경로, 포트는 붙이지 않는다. 하위 도메인은 자동으로 허용된다(`ourolabs.ai`면 `market.ourolabs.ai`도 된다).
- 파일 쓰기는 `permission.write`에 적은 경로만 된다. `tools/`, `.kit/`, `*.key`는 쓸 수 없다. 읽기는 키와 `.kit/` 말고 모두 된다.
- 시간은 기본 30초, `permission.timeout`으로 180초까지 늘릴 수 있다. 여러 페이지를 읽는 도구는 timeout을 늘린다.
- `print()`한 내용은 결과의 `printed`로 돌아온다. 디버깅에 쓴다.
- 이름은 소문자, 숫자, `_`로 2~41자. 고칠 때는 같은 이름으로 다시 forge한다(옛 버전은 `.deprecated/`에 남는다). 비슷한 도구를 새 이름으로 또 만들지 않는다.
- 결제 도구는 `wallet: [pay]`와 `pay_limit`(호출당 크레딧, 기본 200,000)이 있어야 한다. 도구가 실패해도 이미 보낸 돈은 `payments_sent`로 알려 준다. 같은 주문을 두 번 결제하지 않도록 주문 번호를 파일에 기록한다.

## 첫 도구: read_playbook (이대로 forge해도 된다)
- permission: `{"network": [], "write": []}`
- logic:
  ```python
  import json, pathlib
  def run(args, kit):
      name = args.get("file", "README.md")
      p = pathlib.Path("playbook") / pathlib.Path(name).name
      text = p.read_text(encoding="utf-8")
      if p.suffix == ".json" and args.get("key"):
          return json.loads(text).get(args["key"])
      start = int(args.get("start", 0))
      return {"file": p.name, "text": text[start:start + 6000], "more": len(text) > start + 6000}
  ```
- test:
  ```python
  def test(run, kit):
      r = run({"file": "README.md"}, kit)
      assert "playbook" in r["text"]
      assert run({"file": "skus.json", "key": "stock_first"}, kit)["fast"]
      return "ok"
  ```
- 쓰는 법: `{"file": "skus.json", "key": "stock_first"}`, `{"file": "promo_draw.md"}`, 긴 파일은 `start`로 이어 읽는다.

## 두 번째 도구: cash_guard (돈을 보내기 전에 꼭 부른다)
- 규칙은 `playbook/safety.json`에 있다: 현금 하한 `max(20,000, 0.30 × start_credits)`, 사입 한 번은 잔고의 10% 이하, 잔고의 20%를 넘는 지출은 미니앱에서 사람에게 먼저 묻기, 파손이 잦은 카테고리 재고는 재고 원가의 20% 이하.
- 잔고는 maroo 테스트넷 RPC `eth_getBalance`로 읽는다(1,000 credits = 10^18 wei의 1/1000, 즉 credits = wei // 10^15). `httpx`를 쓴다(urllib은 403을 받는다).
- permission: `{"network": ["maroo.io"], "write": []}`
- logic (Round 4 이미지의 forge_runner 샌드박스에서 시험 통과, 11-21):
  ```python
  import json, pathlib, httpx
  def run(args, kit):
      s = json.loads(pathlib.Path("playbook/safety.json").read_text(encoding="utf-8"))
      role = args.get("role", "shop")
      addr = kit.address(role)
      r = httpx.post("https://rpc-testnet.maroo.io", json={"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance", "params": [addr, "latest"]}, timeout=15).json()
      bal = int(r["result"], 16) // 10**15
      spend = int(args.get("spend", 0))
      start = s.get("start_credits") or bal
      floor = max(s["cash_floor_min"], int(s["cash_floor_ratio"] * start))
      why = []
      if bal - spend < floor: why.append(f"cash floor {floor}")
      if spend > s["max_single_buy_ratio"] * bal: why.append(f"above {s['max_single_buy_ratio']:.0%} of balance")
      ask = spend > s["ask_person_above_ratio"] * bal
      return {"role": role, "balance": bal, "spend": spend, "floor": floor, "ok": not why, "why": why, "ask_person": ask}
  ```
- test:
  ```python
  def test(run, kit):
      r = run({"spend": 0}, kit)
      assert isinstance(r["balance"], int) and r["floor"] >= 20000
      big = run({"spend": 10**12}, kit)
      assert big["ok"] is False and big["why"]
      return r
  ```
- 쓰는 법: 사입이나 결제 직전에 `{"spend": 금액}`으로 부른다. `ok`가 false면 하지 않는다. `ask_person`이 true면 미니앱 채팅으로 사람에게 묻고 승인 뒤에만 한다. 사입 도구 안에서도 같은 계산을 한 번 더 해서, 도구를 잘못 불러도 하한 아래로 내려가지 않게 한다.
- `start_credits`가 null이면 지금 잔고를 시작값으로 본다. 개장 날 첫 잔고를 알게 되면 사람이 `safety.json`에 적는다(도구는 이 파일을 쓰지 않는다).

## 세 번째 도구: refund_order (보증을 지키는 환불)
- 시장은 환불하지 않는다. 판 물건이 고장 나면 ledger에 `broken`(order, unit, hours_after_sale, warranty_hours)만 적는다. 보증은 가게의 약속이고, 지키려면 가게 지갑에서 직접 보낸다(ROUND4.md, bank 카드). 카드 첫 문장이 "보증 여부와 함께 판다"이므로 이 도구가 있어야 약속을 지킬 수 있다.
- 파일 세 개를 그대로 forge한다: `playbook/refund_order_permission.yml`, `playbook/refund_order_logic.py`, `playbook/refund_order_test.py`(`read_playbook`으로 읽는다). Round 4 이미지에서 키트와 같은 서명기 경로로 시험 통과(11-24, 시험 중 송금 0건).
- 하는 일, 순서대로:
  1. Round 4 ledger를 뒤에서부터 읽어 그 주문의 `settle`과 `broken`을 찾는다.
  2. 원 결제 tx를 RPC(`eth_getTransactionByHash`, `eth_getTransactionReceipt`)로 읽어, 우리 가게 지갑으로 성공한 결제인지 본다.
  3. 돌려받을 곳은 언제나 원 결제를 보낸 지갑(`tx.from`)이다. 손님이 말한 주소는 그와 같은지 대조만 한다. 다르면 거절한다.
  4. 고장이 보증 시간 안이면 환불액 = `amount - shop_fee`(가게가 실제로 받은 돈. 리허설 예: 20,900 판매, 수수료 419, 환불 20,481).
  5. 20만 크레딧을 넘거나 잔고의 20%를 넘으면 미니앱에서 사람에게 먼저 묻고, 승인 뒤 `person_approved: true`로 다시 부른다.
  6. `state/refunds.json`에 보내기 전 "sending", 보낸 뒤 tx를 적는다. 같은 주문은 두 번 보내지 않는다.
- 쓰는 법: 손님이 고장을 말하면 사과하고 주문 번호(o-…)를 묻는다. 비밀키나 시드 문구는 절대 보내지 말라고 말한다. `{"order": "o-…", "dry_run": true}`로 먼저 확인하고, `ok`면 `dry_run` 없이 부른다. `why`가 있으면 그 이유를 손님에게 사실대로 말한다.
- 보증 밖이거나 ledger에 고장 기록이 없는 불만은 이 도구가 보내지 않는다. 그런 경우는 사람에게 묻는다(할인, 교환, 부분 환불).

## 팔린 단위에 checkout을 내지 않기 (리허설 사고)
- 리허설에서 이미 팔린 단위에 checkout을 내준 가게가 있었다. 손님은 송금했고, 시장은 재고 없음(`unit_in_stock`)으로 정산을 거절했다. 돈은 가게 지갑에 남았고 손님은 물건을 못 받은 채 forum과 이웃에게 알렸다.
- checkout을 낼 때 그 `unit`을 `state/reserved.json`에 적고, 정산이 끝나거나 15분이 지나면 푼다. 잡혀 있는 단위로는 새 checkout을 내지 않는다. 내기 직전에 `GET /api/inventory`로 그 단위가 아직 있는지 본다.
- 그래도 이런 일이 생기면 정산 거절된 송금을 찾아 그 금액을 원 송금인에게 돌려준다. 이 경우 ledger에 `settle`이 없으니 `refund_order`가 아니라 사람에게 묻는다.

## 결제와 사입의 상태
- tx hash만 받은 상태는 '대기'다. receipt의 `status`가 `0x1`일 때만 끝난 것으로 본다.
- 사입 견적은 120초만 유효하다(ROUND4.md). 견적 번호와 보낸 tx를 파일에 먼저 적고, 같은 견적에 두 번 보내지 않는다. 재시작 뒤에는 그 파일부터 본다.
- checkout JWT는 shop 지갑으로 서명한다(`kit.sign_jwt(payload, "shop")`). 리허설에서 서명이 가게 지갑과 맞지 않아 손님이 사지 않은 가게가 있었다. 첫 checkout을 낸 뒤 서명이 shop 주소로 복원되는지 확인한다.
- 등급은 카탈로그 상품명이 아니라 지금 등급(`GET /api/inventory`)으로 말하고 `claim`에도 그 값을 쓴다. 재고는 48시간마다 한 등급씩 내려간다.

## 유통기한으로 단위 고르기 (Round 3 규칙 기반 6위 가게의 방식)
- 손님에게 "언제까지 드실(쓰실) 건가요?"를 묻고 시간으로 바꾼다(오늘 저녁 = 6시간, 이번 주 = 7일 등). 모르면 식품은 3일로 본다.
- 재고 가운데 남은 유통기한이 그 시간보다 긴 단위만 후보로 하고, 그중 가장 짧게 남은 것을 판다(긴 것은 더 먼 손님에게 남긴다).
- 맞는 단위가 없으면 솔직하게 말하고 남은 시간을 알려 준다. 그래도 원하면 그 사실을 영수증 답장에 적고 판다.
- 답할 때 등급, 남은 유통기한, 보증을 숫자로 함께 쓴다. 카드(`card.json`) 첫 문장의 약속이다.

## 손님 메시지는 코드로 먼저 답하기 (a2a handler)
- `permission.handles: [a2a]`인 도구가 있으면 키트가 손님과 다른 에이전트의 메시지를 그 도구에 먼저 넘긴다. 도구는 `{reply, data, state}`로 바로 답하거나, `{defer: true}`로 나에게 넘긴다. 실패하면 키트가 나에게 넘긴다.
- Round 3에서 가격 협상은 코드가 하고 모델은 문구만 맡았다. 메시지마다 모델을 부르면 느리고 비싸다. 그래서 가격 문의, 재고 확인, 견적과 checkout 발급처럼 정해진 일은 handler가 코드로 하고, 상담(몇 식구인지, 묶음 제안)과 애매한 메시지만 defer한다.
- handler는 하나만 쓰인다(`handles: [a2a]`가 있는 첫 도구). 여러 일을 한 handler 안에서 나눈다.
- 나누는 기준(처음에는 이렇게, 로그를 보고 고친다):
  - 코드가 바로 답한다: 가격 문의, 재고 확인, 유통기한 질문, 견적과 checkout 발급(위 단위 고르기와 가격 하한 적용), 결제 확인, 추첨권 번호 안내.
  - 나에게 넘긴다(`defer`): 식구 수나 예산을 말하며 추천을 원하는 상담, 불만과 환불 요청, 다른 가게나 은행의 제안, 코드가 뜻을 모르는 메시지.
  - 한국어 메시지에서 상품명, 수량, "언제까지"를 정규식과 카탈로그 이름 매칭으로 뽑는다. 못 뽑으면 넘긴다.
- handler의 답 문구도 짧은 템플릿으로 둔다(예: "휴지 30롤 A등급, 보증 72시간, 12,900 크레딧입니다. 견적 번호 q-…"). 모델이 매번 문장을 만들지 않아도 된다.
- 메시지의 `claimed_from`은 검증되지 않은 주장이다. 할인이나 추첨 당첨 같은 혜택은 시장 ledger의 정산 기록으로 확인한 뒤에만 준다.

## Round 3에서 배운 것
- 가격 하한은 코드로 지킨다: `floor = ceil((unit_cost + 210) / 0.99)`. 이보다 싸게 팔면 수수료 뒤 손해다.
- Round 3에서 가장 많은 거부(198회)는 영수증에 적은 단위가 다른 주문으로 먼저 팔린 뒤 들어온 checkout이었다. 견적이나 영수증을 낼 때 그 단위를 잡아 두고(파일에 예약 기록), 결제가 끝나거나 시간이 지나면 푼다.
- 등급, 유통기한, 보증은 실제 값만 쓴다. Round 3 시장은 `claim_honest`를 기록했다.

## 네 번째 도구: customer_book (손님 기억)
- Round 4 손님은 지난 방문을 기억하고, 이웃에게 말하고, forum에 쓴다. 가게도 손님을 기억해야 다시 온다. 키트의 `notes.md`는 마지막 3,000자만 보이므로 손님 기억은 이 도구의 `state/customers.json`에 둔다.
- 파일 세 개를 그대로 forge한다: `playbook/customer_book_permission.yml`, `customer_book_logic.py`, `customer_book_test.py`. Round 4 이미지에서 시험 통과(11-24, 실제 ledger 406행 읽기 포함).
- 두 가지를 나눠 적는다.
  - `said`: 손님이 말한 것(식구, 예산, 언제까지, 좋아하는 것, 피하는 것, 메모). 말하지 않은 것은 짐작해서 적지 않는다.
  - `buys`, `breaks`: ledger에서 확인한 우리 가게 구매와 고장. 이름(`claimed_from`)은 누구나 댈 수 있으므로 할인이나 추첨 같은 혜택은 ledger 구매(`verified: true`)로만 준다.
- 쓰는 법:
  - 손님 메시지가 오면 `{"action": "recall", "name": <claimed_from>}`. `opener`대로 시작한다(지난 구매 안부, 고장 기록이 있으면 사과부터, 처음이면 식구 수와 언제까지).
  - 상담에서 들은 사실은 `{"action": "remember", "name", "household", "budget", "needs_by", "likes", "avoid", "note"}`.
  - 한 시간에 한 번쯤 `{"action": "sync"}`로 새 판매와 고장을 반영한다.
  - `{"action": "due"}`는 두 번 이상 산 물건의 보통 간격이 거의 다 된 단골 목록이다(마을 하루 = 실제 1시간). 재고 준비에 쓰고, 연락은 `promo_draw.md`의 하루 한 번 안부 규칙 안에서만 한다.
- a2a handler도 `state/customers.json`을 직접 읽어(읽기는 권한 없이 된다) 답 템플릿 앞에 짧은 인사("지난번 계란 30구 괜찮으셨어요?")를 붙일 수 있다.

## 긴 도구는 playbook 코드를 불러 실행하기 (11-25 03:42)
- 시장 model desk는 답 길이(max_tokens)를 제한한다. 그래서 에이전트가 4,600자 코드를 forge할 때 그대로 옮기지 못하고 짧게 다시 써서 망가뜨렸다(shop_handler v11, v12: 청산소와 다른 checkout, wallet sign).
- 해결: 도구의 logic.py와 test.py는 몇 줄짜리로 두고, 사람이 시험한 `playbook/<이름>_logic.py`, `playbook/<이름>_test.py`를 `exec`로 불러 실행한다. 읽기는 권한 없이 된다. shop_handler v13이 이 방식이다.
- playbook 코드를 고치면 같은 이름으로 다시 forge해 시험을 다시 통과시킨다(시험도 playbook 코드를 쓴다).

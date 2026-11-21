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

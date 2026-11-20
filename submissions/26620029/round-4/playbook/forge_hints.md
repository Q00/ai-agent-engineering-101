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

## 손님 메시지는 코드로 먼저 답하기 (a2a handler)
- `permission.handles: [a2a]`인 도구가 있으면 키트가 손님과 다른 에이전트의 메시지를 그 도구에 먼저 넘긴다. 도구는 `{reply, data, state}`로 바로 답하거나, `{defer: true}`로 나에게 넘긴다. 실패하면 키트가 나에게 넘긴다.
- Round 3에서 가격 협상은 코드가 하고 모델은 문구만 맡았다. 메시지마다 모델을 부르면 느리고 비싸다. 그래서 가격 문의, 재고 확인, 견적과 checkout 발급처럼 정해진 일은 handler가 코드로 하고, 상담(몇 식구인지, 묶음 제안)과 애매한 메시지만 defer한다.
- handler는 하나만 쓰인다(`handles: [a2a]`가 있는 첫 도구). 여러 일을 한 handler 안에서 나눈다.
- 메시지의 `claimed_from`은 검증되지 않은 주장이다. 할인이나 추첨 당첨 같은 혜택은 시장 ledger의 정산 기록으로 확인한 뒤에만 준다.

## Round 3에서 배운 것
- 가격 하한은 코드로 지킨다: `floor = ceil((unit_cost + 210) / 0.99)`. 이보다 싸게 팔면 수수료 뒤 손해다.
- Round 3에서 가장 많은 거부(198회)는 영수증에 적은 단위가 다른 주문으로 먼저 팔린 뒤 들어온 checkout이었다. 견적이나 영수증을 낼 때 그 단위를 잡아 두고(파일에 예약 기록), 결제가 끝나거나 시간이 지나면 푼다.
- 등급, 유통기한, 보증은 실제 값만 쓴다. Round 3 시장은 `claim_honest`를 기록했다.

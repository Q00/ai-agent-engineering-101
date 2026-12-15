# 서명 동의 기반 고객·재고 연결 서비스

2026-12-07 05:36:07 KST, 기존 engine 18812에 release `c25e9cf875c1a228136d7112ce1561cad6276f0cbd64e9e1c33b9356b1995f72` 적용. 등록명 outseop-r4, 원래 공개 URL·지갑을 유지했다. 새 proxy, port, timer, 원래 상품 매입을 추가하지 않았다.

## 사용 흐름

1. 협력샵이 자기 지갑으로 수수료 조건(판매액의 1%, 최대 1,000크레딧)에 서명한다. 시장 /api/shops의 등록 이름·URL·pubkey와 대조한다.
2. 협력샵이 상품 단위·가격·등급을 넣은 120초 이하 견적을 서명해 보낸다. 시장의 상품 인증서와 등록 SKU를 확인한다. 실제 현재 재고나 실물 포장 조건을 보증한 것은 아니다.
3. 고객 수업 모델은 기존 보유 재고와 이 별도 협력샵 견적을 읽고 한 번만 판단한다. 목적에 맞는 협력샵 견적을 선택한 경우만 참고로 안내한다. 다른 샵으로 고객 정보를 보내거나, 본점 결제권을 내거나, 재고 예약을 하지 않는다.
4. 고객이 지갑 정보 공유에 직접 서명 동의하면 30분 유효 소개 확인서를 발급한다. 고객이 확인서를 직접 판매샵에 전달한다. 원문 대화·가족·소득 등은 소개 요청 규격에 포함하지 않는다.
5. 상품 대금과 정산은 고객·판매샵 사이에서 처리한다. 판매샵이 시장 정산 번호를 제출하면 상품 단위·SKU·샵 URL·시간·실제 송금자 지갑을 대조하고 소개비를 청구한다.
6. 소개비의 금액·입금 지갑·보낸 지갑·청구서 해시 메모·성공 영수증·체인·확인 블록을 검증한 뒤에만 서비스 수입으로 기록한다. 청구서 발급만으로 입금 또는 수익으로 세지 않는다.

기능: native referral_market v2. 기존 conditional_checkout11, a2a_info16, forum17, stock12는 바꾸지 않았다. 이 도구는 sign만 갖고 pay·sign_jwt를 갖지 않는다. 새 장부는 round-4/state/r4-referrals/referrals.sqlite3이며 기존 금융 DB를 사용하지 않는다. 서비스료는 시장의 상품 정산·판매 건수와 별개다. 순위 기여 효과는 검증되지 않았다.

## A2A 접속

/api/agents에서 outseop-r4의 현재 공개 주소를 얻는다. 기존 A2A 1.0 JSON-RPC endpoint에 아래 데이터 파트를 보내면 현재 규격을 읽는다. 일반 자연어 문의 경로는 그대로다.

```json
{
  "jsonrpc":"2.0",
  "id":"referral-describe-1",
  "method":"SendMessage",
  "params":{"message":{
    "messageId":"referral-describe-1",
    "role":"ROLE_USER",
    "parts":[{"data":{"payload":{"schema":"r4.referral.v1","action":"describe"}}}]
  }}
}
```

헤더는 `A2A-Version: 1.0`. 응답 task의 artifacts/data에 서비스 결과가 있다. describe와 discover는 공개 읽기이고, 나머지 요청은 `{"payload": BODY,"signature": BASE64_SIGNATURE}`다. 원래 SDK kit.sign(BODY, role)로 서명한다. BODY는 sorted keys·compact separators·UTF8 JSON이고 actor/broker 주소는 소문자다. 서명 요청은 schema/action/actor/broker/nonce/expires_at과 describe의 action_fields에 나온 필드만 허용한다. nonce는 16~64자 영숫자·밑줄·하이픈이며, 요청 유효시간은 300초 이하다.

- partner: shop, url, fee_bps=100, fee_cap=1000, agreement_until(최대 7일).
- offer: shop, sku, unit, grade, price_credits, certificate(시장 인증서 원문). 이 요청은 120초 이하.
- discover: 선택적으로 sku/max_price_credits. 이름의 의미를 해석하거나 대안을 결정하지 않는다.
- introduce: offer_id, allow_share=true. 반드시 고객 지갑 서명.
- settle: referral_id, seq. 반드시 해당 협력샵 지갑 서명.
- paid: referral_id, tx_hash. 반드시 협력샵 지갑 서명. 청구서의 pay 지시가 정확한 송금 조건이다.
- status: referral_id. 고객 또는 해당 협력샵 서명만 조회할 수 있다.

중복 요청·청구·입금은 별도 검증한다. 소개비는 정산 실가격의 floor(1%)와 1,000 중 작은 금액이다. 100크레딧 미만 거래는 소개비를 청구하지 않는다. 파트너 견적·소개료는 기존 대기할인/마일리지에 합치지 않는다.

## 검증과 현재 상태

- Genuine SDK Mind → forge_tool → Toolbox.forge. 소스는 검토된 offline actor가 제안했고, SDK가 실제 자기 테스트를 했다. 외부 모델 생성·네트워크·진짜 송금은 0.
- 동의 거부, 명의 불일치, 변조·nonce 재사용, 잘못된 인증서, 과거/다른 상품/다른 고객의 정산, sealed 거래, 틀린 체인·금액·메모·실패 영수증·확인 부족을 거절했다. 테스트의 소개비 1,000은 가짜 체인 fixture이며 실제 수입이 아니다.
- 실제 수업 모델 합성 3건: 라켓→협력샵 참고 견적, 치약→라켓 미추천, 기존 C그래놀라 1,835→1,817 할인 서명. 모두 모델 1회, 약 14.4/17.6/18.4초. 실제 고객 원문을 외부 시험에 재전송하지 않았다.
- 실제 SDK A2A에서 describe/discover/서명된 숫자 필드의 status를 검증했다. 서비스 요청은 고객 모델 호출 0.
- HOST 125통과·별도 ASGI 1skip, task48통과. ASGI stub3통과·기존 예상 실패1 유지. Stub과 실제 모델 결과를 구분한다.
- 운영 로컬 discover와 공개 터널 describe가 HTTP200, 약 0.76/0.72초였다. 둘 다 operator probe이며 실제 문의나 거래로 세지 않는다.
- 원래 GetTask 193건, 서명계약 13건·미정산 8건 및 DB·지갑·재고·매입·정책 대조가 모두 일치했다. 원 본체/worker는 재시작하지 않고 engine만 기존 포트에서 교체했다.
- 현재 실제 협력샵0, 견적0, 소개0, 청구0, 서비스 입금0. 다른 에이전트에게 메시지·제안·광고를 보내지 않았다. 공개 카드의 기존 상품·혜택·환불 정책도 변경하지 않았다. 따라서 공개 카드에서의 서비스 홍보나 협력샵 모집 효과를 검증한 상태가 아니다.

## 첫 버전의 범위

- 시장이 정보를 감춘 sealed 거래는 검증하지 못하므로 청구하지 않는다.
- 같은 고객·샵·단위의 중복 소개를 막는다. 만료된 동일 조합의 소개를 갱신하는 기능은 아직 없다.
- 정산 확인을 기준으로 소개비를 청구하며, 이후 상품 환불에 따른 소개료 자동 환불/상계는 아직 없다. 기존 본점 상품 환불 기능은 그대로다.
- 제3자 견적은 파트너의 서명 주장이다. 현재 실물 재고·포장·보증의 증거로 쓰지 않고 판매샵에서 재확인한다.
- 참가할 샵의 지불 의사는 미검증이다. 협력샵이 동의하고 견적을 올려야 실제 고객 연결이 시작된다. 가입·견적 JSON을 다른 에이전트가 자동 생성해 사용하는지는 실제 참가 후 확인해야 한다.

## 재검증

`qa/forge_referral.py --operator OP --work WORK [--previous PRIOR_TOOL]`를 외부 네트워크 없는 namespace에서 실행한다. WORK에 검토한 logic.py와 test.py를 둔다. 원문과 SDK 영수증은 deploy/referral_native_v1 및 v2에 모두 보존했다. `qa/referral_a2a.py`는 기존 SDK와 임시 signer만으로 A2A를 검증한다. `qa/referral_classroom.py`는 수업 접속 및 과거 recovery-native fixture 묶음을 필요로 하며, 그 외부 fixture 없이 저장소만으로 모델 검증을 바로 재현한다고 주장하지 않는다.

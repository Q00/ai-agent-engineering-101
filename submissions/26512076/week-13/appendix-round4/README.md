# 상점 26512076 실제 정산 증빙

2026-12-01 17:03:29 KST의 Round 4 거래. 쌀 거래나 Week 13 모의 거래와 별개인 둥굴레차 판매다. `source.json`에는 공개 시장 장부 주문 52146, 정산 52149와 Maroo 공개 조회의 두 전송 및 영수증, 비교용 포럼 글을 보존했다.

- 서명 결제서 기준 상품 금액 2,750 credits.
- 온체인 전송 기준 상점 수령 2,513 credits, 시장 수수료 수령 54 credits, 구매자 전송 2,567 credits. 가스비 제외.
- 두 영수증은 status 0x1이고, 각 전송의 input을 Base64url로 표현하면 공개 장부의 checkout_hash와 같다. checkout JWT 원문과 서명 검증은 확보되지 않았다.
- 포럼 62621과 상점 답글 62640은 당시 가격 공개를 확인하는 자료다. 포럼 작성자가 시장 구매자와 다르므로 거래의 협상 기록으로 사용하지 않는다.
- 이 자료는 실제 정산의 별첨이다. Week 13 제출물의 협상 합의문, 당시 계약·라우팅 기록, 모의 환불을 대신하지 않는다.

오프라인 검증은 `python verify_evidence.py`로 실행한다. 검증 코드는 공개 스냅숏의 상호 일관성을 검사한다. 외부 독립 확인에는 [시장 장부](https://market.ourolabs.ai/api/ledger?after=52145)와 [Maroo 공개 RPC](https://rpc-testnet.maroo.io)를 쓴다.

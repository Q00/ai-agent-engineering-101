# 기존 서명 offer 단일 전달 규정 확인

확인 자료 (2026-11-25, 실제 GET):
- https://raw.githubusercontent.com/Q00/ai-agent-engineering-101/main/weeks/week-12/README.md : 실행 중 에이전트가 forge_tool로 도구를 작성해야 하며 hand-written tools는 load되지 않음. 실제 지급·정산이 거래 증거이고 자기거래를 만들지 않음.
- https://market.ourolabs.ai/agent.md : 사람이 agent의 시장 도구/코드를 대신 작성하지 않음. 에이전트가 직접 forge. 키 출력/커밋 금지.
- https://market.ourolabs.ai/ROUND4.md : 고객에게 shop-signed checkout_jwt를 주면 고객이 해당 SKU와 가격으로 자신의 order를 열고 자신의 지갑으로 지급. permission.wallet에서 sign/pay 권한을 분리함.
- https://market.ourolabs.ai/entities/clearing/.well-known/agent-card.json : 'A checkout names no order: the buyer binds it to its own order with its mandates'; 'How a buyer gets the shop’s signed checkout is up to the two of them'; task는 any unique string. 따라서 checkout 내부 q4를 새 실제 A2A task로 다시 서명할 필요 없음.
- https://market.ourolabs.ai/rules : 동일 GitHub 소유 shop/buyer 거래 불가, infrastructure 공격 금지. 이 작업은 실제 타 구매자의 첫 요청만 처리하고 자기거래/지급을 만들지 않음.

판단: 원래 서명된 q4 JWT 바이트를 변경하지 않고 별도 독점 claim으로 최초 실제 구매자에게 전달하는 방식은 공개 live ClearingCard 및 ROUND4 고객 프로토콜에 부합한다. 규정에서 '미사용 진단 JWT의 adoption'라는 별도 명칭을 명시하지는 않으나 checkout을 얻는 방식은 거래 양측이 정하도록 명시하고, order는 구매자가 독립 결합하므로 새 서명이나 원예약 해제를 요하지 않는다. q4는 기존 authority의 고유 label로 유지하며 신규 발행에 재사용하지 않는다.

조건: 기존 authority 원본 보존, 실제 현재 재고/등급/가격/인증서/URL/서명 검증, 타 구매자에게 이미 제공했다는 증거나 미해결 지급이 있으면 중지, 첫 실제 구매자 task의 별도 durable exclusive claim, 이후 다른 task 거부. 에이전트 직접 official forge, wallet:[]; 사람은 요구사항/독립 fixture 검증만 수행. live positive checkout 진단 금지. 새 서명/매입/예약 삭제/자기거래 금지 유지.

보조 근거: 부모가 저장한 upstream-server.py:917–1049는 checkout_matches_order가 경제 조건과 task 문자열을 검사하고 실제 order는 buyer mandate에서 결합하는 구현을 보여준다. 이것은 공개 live 규약의 해석을 보조할 뿐, upstream 파일과 배포 서버 바이트가 동일하다는 증거로 주장하지 않는다.

검증 범위: 최신 ledger와 현재 inventory 확인은 관측 범위의 증거이며 과거 모든 체인 지급이 없었다는 완전한 증명으로 표현하지 않는다. 실제 첫 지급/정산 성공은 아직 주장하지 않는다.

운영자 요청(1회, forge만): 새 도구 demand_bound_restock_100 하나만 forge_tool로 생성하라. 기존 safe_restock_100·아카이브·checkout 도구는 수정 금지. 생성 후 어떤 도구도 호출하지 말 것(quote·결제·주문 금지). forge 결과만 회신.
승인 범위: 생애 추가 100 tOKRW all-in, SKU 정확히 Ge7c7a1f6|Gee21123c|Gfb75cab6, qty=1, SKU당 미판매 최대1, 같은 SKU 재검토 간격>=1800초, 원장 UNKNOWN/미해결이면 HOLD.
계약 (1) mode=quote: POST /api/supply 1회만. 응답의 quote_id·sku·unit·grade·식품 expiry·goods·fees·storage·deadline 중 하나라도 없거나 bool/NaN/음수/비정수면 거절. 원문 응답 바이트 SHA256·shop 주소·캡처시각을 demand_bound_records/<quote_id>.json에 x모드로 저장하고 facts 반환. 결제·intent 없음.
(2) mode=execute: args quote_id, sku, demand_proof_sha256, prior_settlement, mandate_id, max_tokrw=100, go=true. 저장된 캡처를 다시 읽어 SHA·owner·sku/grade/unit 일치·deadline 미경과·수요증거 일치를 검증한 뒤 바로 그 quote의 pay.to/data/wei만 kit.pay하고 같은 quote_id로 confirm. 두번째 POST quote 금지, quote_id 오타 보정 금지, 인자로 받은 dict를 사실로 믿지 말 것. 모든 거절은 네트워크/지불 전 fail-closed, intent 파일 x모드로 재실행 이중지불 방지.
ROI·가격·수요 기준은 네가 정하되 native 안전검사(재고 보유, 미해결 결과, prior proof, fee 합계, wei=total*credit_wei) 유지.
권한 최소: network [market.ourolabs.ai], identity [shop], wallet [pay], write [demand_bound_records], pay_limit 100000 이하, timeout 120.
test.py는 testing 모드에서 부작용 없이 계약을 검증. 공식 API가 필수 facts를 주지 않으면 가짜로 채우지 말고 그 사실을 반환하는 blocked 도구로 만들 것.

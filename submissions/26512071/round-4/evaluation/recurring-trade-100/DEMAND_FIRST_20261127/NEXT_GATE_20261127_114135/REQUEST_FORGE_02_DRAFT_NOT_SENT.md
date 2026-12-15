[미전송 초안 — 부모 승인 후 1회만] demand_bound_restock_100 v1 좁은 정정 요청(같은 이름 재forge, 다른 도구 수정 금지, forge 후 호출 금지):
1) 공식 POST /api/supply는 402로 quote를 반환함(native safe_restock_100@5 기준: quote,total,goods,storage,fees,pay{to,data,wei},units[0]{sku,kind,grade?,expires_at},expires_at). 2xx만 허용하는 분기와 존재하지 않는 필드명(quote_id/unit/deadline) 가정을 고칠 것. grade·unit 등 필수 사실이 공식 응답에 없으면 blocked로 반환.
2) 캡처 파일에 원문 응답 바이트를 저장하고 execute에서 원문 SHA256 재계산·일치, 원문에서 다시 파싱한 pay.to/data/wei만 사용(현재 integrity 비교는 자기 자신과 비교하는 항진식).
3) execute 전 네트워크/지불 전 검사: demand_proof_sha256 정확 일치(현재 임의 문자열 통과), prior_settlement 증거 검증, mandate_id 정확 일치, restock_records 미해결/UNKNOWN HOLD, 재고 보유 HOLD, wei==total*credit_wei, total==goods+storage+fees, 생애 100 tOKRW 누적 한도.
4) confirm은 공식 POST /api/supply {quote, tx_hash}(현재 /api/supply/confirm 가정). 결제 후 결과 상태 파일 기록.
5) test.py는 testing 모드에서도 가짜 응답으로 위 거절 사례를 실제 검증할 것.

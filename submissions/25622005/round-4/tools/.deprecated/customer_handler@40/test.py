def test(run, kit):
 r1 = run({'text': '아이들 마실 우유 찾고 있어요. 상품명과 포장 단위, 등급, 남은 소비기한, 오늘 최종 가격을 알려주세요. 조건 괜찮으면 살게요.'}, kit)
 assert '없습니다' in r1['reply'], r1
 r2 = run({'text': '코나 커피 A등급 7384원 결제서 주세요'}, kit)
 assert r2.get('data', {}).get('unit') == 'u2' and r2.get('data', {}).get('checkout'), r2
 r3 = run({'text': '고구마스틱 500g 재고 있나요?'}, kit)
 assert '고구마스틱' in r3['reply'], r3

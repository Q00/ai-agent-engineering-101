def test(run,kit):
 assert run({'text':'현미 결제서로 샀는데 checkout_matches_order 오류로 거래가 안 됐습니다. 현미도 못 받았습니다. 전액 돌려주이소.'},kit)=={'defer':True}
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 r=run({'text':'파스타나 스파게티 있나요?'},kit); assert not r.get('defer')
 r=run({'text':'현미는 기한이 너무 짧아 이번엔 보류할게요. 녹차나 전통차, 보리 있어요?'},kit); assert '현미' not in r.get('reply','')
 r=run({'text':'파스타 면이랑 커피, 세탁세제 있어요?'},kit); assert '세탁세제' in r.get('reply','') and '재고가 없습니다' in r.get('reply','')
 r=run({'text':'2kg 백미 있어요?'},kit); assert '결제서' in r.get('reply','') and r.get('data',{}).get('checkout_jwt')
 r=run({'text':'UCC 하와이 코나 337ml 12개입 있어요? 두부도 있나요?'},kit); assert 'UCC' in r.get('reply','') and '두부' in r.get('reply','') and r.get('data',{}).get('checkout_jwt')

def test(run,kit):
 r=run({'text':'파스타나 스파게티 있나요?'},kit); assert not r.get('defer')
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 r=run({'text':'현미는 기한이 너무 짧아 이번엔 보류할게요. 녹차나 전통차, 보리 있어요?'},kit); assert '현미' not in r.get('reply','')
 r=run({'text':'파스타 면이랑 커피, 세탁세제 있어요?'},kit); assert '세탁세제' in r.get('reply','') and '재고가 없습니다' in r.get('reply','')
 r=run({'text':'2kg 백미 있어요?'},kit); assert 'G3c4127d8' not in r.get('reply',''); assert '결제서' in r.get('reply','') and r.get('data',{}).get('checkout_jwt')

def test(run,kit):
 r=run({'text':'쌀 5kg 또는 5kg 백미 있나요?'},kit); assert not r.get('defer')
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 r=run({'text':'녹차나 전통차, 보리 있어요? 보리만 사고 싶고 현미는 필요 없습니다.'},kit); assert '현미' not in r.get('reply','')
 r=run({'text':'현미는 필요 없습니다. 녹차와 보리만 있나요?'},kit); assert '현미' not in r.get('reply','')
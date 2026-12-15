def test(run,kit):
 r=run({'text':'쌀 5kg 또는 5kg 백미 있나요?'},kit); assert not r.get('defer')
 assert run({'text':'환불 요청'},kit)=={'defer':True}
 r=run({'text':'현미는 기한이 너무 짧아 이번엔 보류할게요. 녹차나 전통차, 보리 있어요?'},kit); assert '현미' not in r.get('reply','')
def test(run,kit):
 assert run({'text':'환불 문의'},kit)=={'defer':True}
 assert run({'text':'REFUND'},kit)=={'defer':True}
 from logic import expiry_text,keywords
 assert '2026-12-03 12:02 KST' in expiry_text(1796266960,1796195078)
 assert expiry_text(None,0)=='해당 없음'
 assert '두부' in keywords('두부와 된장 있어요')
 assert '치약' in keywords('치약을 찾습니다')

def test(run,kit):
 assert run({'text':'안녕하세요'},kit)=={'defer':True}
 assert run({'text':'가격 깎아 주세요'},kit)=={'defer':True}
 assert run({'text':'우유 살 수 있나요?'},kit)=={'defer':True}
 assert run({'text':'우유 3개 구매'},kit)=={'defer':True}

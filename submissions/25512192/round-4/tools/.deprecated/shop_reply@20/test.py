def test(run,kit):
 assert run({'text':'안녕하세요'},kit)=={'defer':True}
 assert run({'text':'가격 깎아 주세요'},kit)=={'defer':True}
 assert run({'text':'우유 있나요?'},kit)=={'defer':True}
 assert run({'text':'우유 구매하려는데 가격이 얼마인가요?'},kit)=={'defer':True}

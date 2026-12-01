def test(run,kit):
 assert run({'text':'환불 부탁해요'},kit)=={'defer':True}
 assert run({'text':'날씨 어떻습니까'},kit)=={'defer':True}
 assert run({'setup':True},kit)['ok']

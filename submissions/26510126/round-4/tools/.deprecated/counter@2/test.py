def test(run,kit):
 assert run({'text':'환불 문의'},kit)=={'defer':True}
 assert run({'text':'REFUND'},kit)=={'defer':True}
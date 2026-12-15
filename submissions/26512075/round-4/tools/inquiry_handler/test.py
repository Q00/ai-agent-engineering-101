def test(run,kit):
 assert run({'data':{'intent':'confirm','sku':'S'}},kit)=={'defer':True}
 assert run({'text':'쌀 1개 문의합니다'},kit)=={'defer':True}

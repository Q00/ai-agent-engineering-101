import tempfile,os
class K:
    testing=True

def test(run,kit):
    assert run({'text':'김치 문의','data':{},'task_id':'t'},kit)['testing'] is True
    assert run({'text':'김치 구매','data':{'sku':'G02f9f99c','intent':'buy'},'task_id':'t'},kit)['testing'] is True
    assert run({'text':'상품 목록','data':{},'task_id':'t'},kit)['testing'] is True
    assert run({'text':'김치와 걸이 구매','data':{'sku':'G02f9f99c','intent':'buy'},'task_id':'t'},kit)['testing'] is True
    assert run({'text':'구매','data':{'intent':'buy'},'task_id':''},kit)['testing'] is True

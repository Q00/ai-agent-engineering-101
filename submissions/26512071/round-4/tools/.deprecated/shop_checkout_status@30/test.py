import sys, types
class K:
    testing=True

def test(run,kit):
    assert run({'text':'김치 문의'},kit)['testing'] is True
    assert run({'text':'김치 구매','data':{'sku':'G02f9f99c','intent':'buy'},'task_id':'t'},kit)['testing'] is True
    assert run({'text':'김치 가격만, 구매아님'},kit)['testing'] is True
    assert run({'text':'상품 목록'},kit)['testing'] is True
    assert run({'text':'김치와 걸이 구매','data':{'sku':'G02f9f99c','intent':'buy'},'task_id':'t'},kit)['testing'] is True

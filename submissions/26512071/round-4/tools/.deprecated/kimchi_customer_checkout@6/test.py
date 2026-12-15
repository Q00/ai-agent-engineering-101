import tempfile,os

def test(run,kit):
    assert kit.testing is True
    r=run({'data':{'intent':'buy','price':1,'claim':'A'},'task_id':'t'},kit)
    assert r.get('state')=='rejected' and r.get('reason')=='testing_forbidden'
    return True

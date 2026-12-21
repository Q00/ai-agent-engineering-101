import tempfile, os

def test(run,kit):
    r=run({'people':['김경천-019d']},kit)
    assert r['path']=='data/people.db'
    assert r['people']==1
    a=run({'op':'affinity','person':'test-person','delta':5,'reason':'test','evidence':'test'},kit)
    assert a['affinity_added']==1
    p=run({'op':'portrait','person':'test-person','text':'테스트 인물 글','evidence':'test'},kit)
    assert p['portrait_added']==1

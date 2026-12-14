def test(run,kit):
    rows=[{'author':'customer','id':5,'role':'buyer','text':'둥굴레차 찾고 있어요'},{'author':'customer','id':6,'text':'둥굴레차 샀어요'},{'author':'customer','role':'shop','id':7,'text':'둥굴레차 찾습니다'},{'author':'customer','id':8,'role':'buyer','text':'독도사랑 새청무 쌀 찾고 있어요'}]
    out=run({'posts':rows},kit)['matches']
    assert [5,'G0746760c'] in out
    assert [8,'G08f8a849'] in out
    assert run({'op':'revision'},kit)['revision']=='buyer-thread-offer-v1'

def test(run,kit):
 rows=[{'author':'customer','id':5,'role':'buyer','text':'둥굴레차 찾고 있어요'},{'author':'customer','id':6,'text':'둥굴레차 샀어요'},{'author':'customer','role':'shop','id':7,'text':'둥굴레차 찾습니다'}]
 assert list(map(list,run({'posts':rows},kit)['matches']))==[[5,'G0746760c']]
 assert run({'op':'revision'},kit)['revision']=='buyer-thread-offer-v1'
def test(run,kit):
    cases=(('C',7200,'계란','deny'),('C',7200,'임박 계란','allow'),
           ('C',7200,'임박은 제외','deny'),('C',1800,'떨이 계란','deny'),
           ('C',10800,'계란','allow'),('A',7200,'계란','allow'))
    for grade,secs,text,result in cases:
        out=run({'op':'p1_life_fixture','grade':grade,'seconds':secs,'text':text},kit)
        assert out['allowed']==(result=='allow')

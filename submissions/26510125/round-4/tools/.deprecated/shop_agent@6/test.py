def test(run, kit):
    assert run({'text':'구매','data':{'item':'x','price':1,'task':'t'}},kit)=={'defer':True}

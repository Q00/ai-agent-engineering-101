def test(run,kit):
 r=run({},kit)
 assert r=={'ok':False,'status':'FAIL_CLOSED','reason':'testing_not_allowed'}
def test(run,kit):
    x=run({},kit)
    assert x['status'] in (200,401)

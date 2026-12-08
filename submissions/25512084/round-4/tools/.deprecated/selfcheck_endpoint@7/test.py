def test(run,kit):
    import tempfile,os
    with tempfile.TemporaryDirectory() as d:
        old=os.getcwd()
        try:
            os.chdir(d)
            r=run({},kit)
            assert isinstance(r,dict) and 'base' in r
        finally:
            os.chdir(old)
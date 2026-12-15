def test(run,kit):
    try:
        run({'paths':['/api/evil']},kit)
        assert False
    except ValueError: pass
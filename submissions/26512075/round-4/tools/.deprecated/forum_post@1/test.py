def test(run,kit):
    for text in ('','a'*2001):
        try: run({'text':text},kit); assert False
        except ValueError: pass
def test(run,kit):
 r=run({'text':'없는 품목'},kit); assert isinstance(r,dict) and 'reply' in r

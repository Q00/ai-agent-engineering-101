def test(run,kit):
 assert kit.testing
 x=run({'hours':24},kit)
 assert isinstance(x,dict) and 'rows' in x and 'complete' in x

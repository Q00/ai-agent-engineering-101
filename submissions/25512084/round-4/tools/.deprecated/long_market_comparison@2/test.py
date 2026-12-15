def test(run,kit):
 assert kit.testing
 x=run({'hours':24,'skus':['NONEXISTENT_SKU']},kit)
 assert isinstance(x,dict) and x['rows']==[] and 'complete' in x

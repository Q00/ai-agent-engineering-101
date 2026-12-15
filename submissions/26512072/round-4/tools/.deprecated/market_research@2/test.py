def test(run,kit):
 x=run({'skus':['G00b8acf0']},kit)
 assert '/api/restock' in x

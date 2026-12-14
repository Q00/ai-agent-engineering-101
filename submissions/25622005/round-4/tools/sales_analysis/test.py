def test(run,kit):
 x=run({'hours':3,'limit':5},kit)
 assert x['hours']==3 and isinstance(x['items'],list) and 'seq' in x
 for i in x['items']:
  assert i['min']<=i['median']<=i['max'] and i['count']>0

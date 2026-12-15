def test(run,kit):
 for x in [{'mode':'buy','qty':4},{'mode':'buy','qty':0},{'mode':'wrong'}]:
  try: run(x,kit); assert False
  except ValueError: pass

def test(run,kit):
 a={'sku':'G02f9f99c','grade':'B','price':9700}
 assert run(a,kit)=={'caps':{'b':9700,'c':4700},'previous_price':8400}
 for extra in ({'grade':'C'},{'test_list':9500},{'test_now':201},{'price':15000}):
  try:run(dict(a,**extra),kit)
  except ValueError:continue
  raise AssertionError(extra)
 return True
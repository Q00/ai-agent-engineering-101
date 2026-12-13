def test(run,kit):
 try:
  run({'sku':'x','qty':21},kit)
  assert False
 except ValueError: pass

def test(run,kit):
 try:run({'part':'../logic'},kit)
 except ValueError:pass
 else:assert False
 x=run({'part':'logic','offset':9000},kit);assert isinstance(x['ok'],bool)

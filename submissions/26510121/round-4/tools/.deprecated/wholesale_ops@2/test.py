def test(run, kit):
    x=run({'op':'catalog'},kit); assert isinstance(x,dict)
    y=run({'op':'restock'},kit); assert isinstance(y,dict)

def test(run, kit):
    x=run({'op':'catalog'},kit); assert x['status']==200
    y=run({'op':'restock'},kit); assert y['status']==200

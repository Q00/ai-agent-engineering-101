def test(run, kit):
    for k in ['catalog','demand','restock','prices']:
        out=run({'kind':k}, kit)
        assert isinstance(out, (dict,list))

def test(run,kit):
    import json
    assert isinstance(run({'op':'requests'},kit)['requests'],list)
    x=json.loads(run({'op':'cards'},kit)); assert 'wholesale' in x and 'clearing' in x

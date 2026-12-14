def test(run,kit):
    import json
    x=json.loads(run({'limit':2},kit))
    assert '/api/demand' in x and '/api/restock' in x

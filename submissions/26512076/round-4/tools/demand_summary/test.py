def test(run,kit):
    import json
    x=json.loads(run({'limit':2},kit)); assert '/api/demand' in x and '/api/restock' in x
    y=json.loads(run({'op':'candidates','limit':2},kit)); assert 'candidates' in y and len(y['candidates'])<=2 and 'restock' in y

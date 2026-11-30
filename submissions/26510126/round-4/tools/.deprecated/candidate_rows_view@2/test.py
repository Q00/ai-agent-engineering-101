def test(run, kit):
    for args in ({'limit': 1}, {'source': 'compare', 'limit': 1}):
        result = run(args, kit)
        assert len(result['rows']) == min(1, result['total'])
    for row in result['rows']:
        assert row['text'] and row['unit'] and row['price'] > 0

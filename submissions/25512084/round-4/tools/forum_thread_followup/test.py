def test(run,kit):
    scan=run.__globals__['scan']
    got=scan(lambda c: [{'id':21,'thread':20}] if c is None else [{'id':20,'thread':None},{'id':21,'thread':20}], {20,25})
    assert got['found']==[20] and got['not_visible']==[25] and [x['id'] for x in got['visible_replies']]==[21]
    assert scan(lambda c:{}, {20})['errors']
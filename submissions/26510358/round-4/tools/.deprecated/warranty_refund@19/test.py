def test(run,kit):
 r=run({'mode':'discover','entity':'bank'},kit);assert r.get('ok') is True
 r=run({'mode':'refund'},kit);assert r.get('error')=='invalid_order'
 r=run({'mode':'refund','order':'missing','settle_seq':85106,'broken_seq':87095},kit);assert r.get('warranty_ready') is True

def test(run,kit):
 r=run({'mode':'discover','entity':'bank'},kit)
 assert r.get('ok') is True
 r=run({'mode':'refund'},kit)
 assert r.get('ok') is False and r.get('error')=='invalid_order'
 r=run({'mode':'refund','order':'missing-seq-order'},kit)
 assert r.get('ok') is False and r.get('warranty_ready') is True

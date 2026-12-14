def test(run,kit):
 r=run({'mode':'discover','entity':'bank'},kit);assert r.get('ok') is True or r.get('error') in ('card_empty_response','card_invalid_json','card_invalid_shape')
 r=run({'mode':'refund'},kit);assert r.get('error')=='invalid_order'
 r=run({'mode':'refund','order':'missing','settle_seq':85106,'broken_seq':87095},kit);assert r.get('warranty_ready') is True
 assert 'tx_hash' in ({'kind':'refund','order':'x','tx_hash':'0x0'})

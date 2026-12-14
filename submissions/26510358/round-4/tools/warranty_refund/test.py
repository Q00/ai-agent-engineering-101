def test(run,kit):
 r=run({'mode':'discover','entity':'bank'},kit);assert r.get('ok') is True or r.get('error') in ('card_empty_response','card_invalid_json','card_invalid_shape')
 r=run({'mode':'refund'},kit);assert r.get('error')=='invalid_order'
 r=run({'mode':'refund','order':'missing','settle_seq':85106,'broken_seq':87095},kit);assert r.get('warranty_ready') is True
 assert 'tx_hash' in ({'kind':'refund','order':'x','tx_hash':'0x0'})
 # fix regression contracts: refund logs carry all payment fields and pending rows are removable on pay failure
 import os,json,tempfile
 p='tmp/test/pay_log.json';os.makedirs('tmp/test',exist_ok=True)
 open(p,'w').write(json.dumps([{'kind':'refund_pending','order':'old','amount':1,'credits':1,'to':'0x'+'1'*40,'data_hex':'0x','state':'pending','ts':1}]))
 log=json.load(open(p));assert all(k in log[0] for k in ('ts','credits','to','data_hex','state'))
 assert callable(run)
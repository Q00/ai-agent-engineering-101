def test(run,kit):
 assert run({'tx_hash':'bad'},kit)['error']=='invalid hash'

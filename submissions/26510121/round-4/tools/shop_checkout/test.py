def test(run, kit):
 result = run({'sku':'example','unit':'example','price':100}, kit)
 assert result == {'error':'use_reserved_a2a_checkout'}
 assert 'checkout_jwt' not in result

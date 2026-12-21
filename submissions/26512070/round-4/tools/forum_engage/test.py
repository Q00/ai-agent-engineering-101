def test(run,kit):
 assert callable(run)
 result=run({'op':'track'},kit)
 assert 'tracked' in result and isinstance(result['posts'],list)
 for p in result['posts']:
  assert 'identity_caveat' in p and 'market_visits' in p and 'public_purchases' in p

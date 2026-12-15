import time

def test(run, kit):
    x=run({'test_last':900,'test_review':900},kit)
    assert x['todo'][0].startswith('forum_post') and x['todo'][1].startswith('market_review'), x
    n=time.time()
    x=run({'test_last':n,'test_review':n,'test_improve':n-3*3600},kit)
    assert x['todo'][0].startswith('improve_log') and '3시간' in x['todo'][0], x
    x=run({'test_last':n,'test_review':n,'test_improve':n},kit)
    assert not any(s.startswith('improve_log') for s in x['todo']), x
    x=run({'test_last':n,'test_review':n,'test_improve':n,'test_prices_at':n-7200},kit)
    assert any(s.startswith('sales_ledger') and '120분' in s for s in x['todo']), x
    x=run({'test_last':n,'test_review':n,'test_improve':n,'test_prices_at':n},kit)
    assert not any(s.startswith('sales_ledger') for s in x['todo']), x

def test(run,kit):
    r=run({'url':'https://burns-advisor-threatening-supplemental.trycloudflare.com','text':'테스트'},kit)
    assert isinstance(r,dict)
    assert 'base' in r and r['base'].startswith('https://')
    assert 'card_status' in r or 'card_error' in r

def test(run, kit):
    out = run({'text': '', 'data': {}}, kit)
    assert isinstance(out, dict) and 'reply' in out
    bad = run({'text': '', 'data': {'checkout_id': 'co-none', 'receipt': {'tx_hash': '0x0'}}}, kit)
    assert bad.get('state') == 'rejected'
    return True

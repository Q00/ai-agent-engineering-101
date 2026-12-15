def test(run, kit):
    result = run({}, kit)
    assert result['source'] == 'https://market.ourolabs.ai/ROUND4.md'
    assert [entry['text'] for entry in result['matches']] == ['A checkout_jwt includes iat.', 'GET /api/ledger returns settlement evidence.']
    assert all(entry['section'] == '# Rules' for entry in result['matches'])
    return {'checkout_and_ledger_extraction': True}

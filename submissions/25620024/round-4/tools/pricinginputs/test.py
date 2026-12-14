def test(run, kit):
    read_inputs = run.__globals__['read_inputs']
    files = {
        'policy.json': {'version': 3, 'price': {'mode': 'dynamic'}, 'refund': {'example': True}, 'needs_hq_approval': ['example']},
        'data/prices.json': {'updated_at': 100, 'skus': {'oat': {'A': {'min': 900}}}},
    }
    result = read_inputs(files.__getitem__)
    assert result['policy.json']['price']['mode'] == 'dynamic'
    assert result['policy.json']['refund'] == files['policy.json']['refund']
    assert result['policy.json']['needs_hq_approval'] == ['example']
    assert result['data/prices.json']['sample'][1]['A']['min'] == 900
    assert result['data/prices.json']['updated_at'] == 100
